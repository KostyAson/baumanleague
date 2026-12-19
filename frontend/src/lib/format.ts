import type { MatchListItem, TournamentType } from '../api/client';

export interface MatchDateParts {
  day: string;
  month: string;
  dateLabel: string;
  timeLabel: string | null;
  weekday: string;
  fullLabel: string;
  dateTime: string | null;
}

const MOSCOW_TIME_ZONE = 'Europe/Moscow';

const dayMonthFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  day: 'numeric',
  month: 'short',
});

const timeFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
});

const weekdayFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  weekday: 'short',
});

const fullDateFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

const matchDateTimeFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

const matchShortDateFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

const matchDayKeyFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: MOSCOW_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

const matchDayWeekdayFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  weekday: 'long',
});

const matchDayDateFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: MOSCOW_TIME_ZONE,
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

const UNDATED_DAY_KEY = 'undated';
const UNDATED_DAY_LABEL = 'Дата не назначена';

const dateOnlyDayMonthFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: 'UTC',
  day: 'numeric',
  month: 'short',
});

const dateOnlyYearFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: 'UTC',
  year: 'numeric',
});

const EMPTY_DATE: MatchDateParts = {
  day: '—',
  month: '',
  dateLabel: 'Дата не назначена',
  timeLabel: null,
  weekday: '',
  fullLabel: 'Дата матча не назначена',
  dateTime: null,
};

function partValue(parts: Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): string {
  return parts.find((part) => part.type === type)?.value ?? '';
}

export function getMatchDateParts(value?: string | null): MatchDateParts {
  if (!value) return EMPTY_DATE;

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return EMPTY_DATE;

  const parts = dayMonthFormatter.formatToParts(date);
  const day = partValue(parts, 'day');
  const month = partValue(parts, 'month').replace('.', '');
  const timeLabel = timeFormatter.format(date);
  const weekday = weekdayFormatter.format(date).replace('.', '');
  const dateLabel = month ? `${day} ${month}` : day;

  return {
    day,
    month,
    dateLabel,
    timeLabel,
    weekday,
    fullLabel: fullDateFormatter.format(date),
    dateTime: value,
  };
}

/** Дата и время матча без дня недели: «21 ноября 2026 г. в 20:00». */
export function formatMatchDateTime(value?: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return matchDateTimeFormatter.format(date);
}

/** Короткая дата матча с годом: «20 сент. 2020». */
export function formatMatchShortDate(value?: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return matchShortDateFormatter.format(date).replace(/\s*г\.$/, '');
}

export interface MatchDayInfo {
  /** Ключ дня по часовому поясу лиги (YYYY-MM-DD) или `undated`. */
  key: string;
  /** Подпись для заголовка блока: «Воскресенье, 20 сентября 2026». */
  label: string;
}

export function capitalize(value: string): string {
  if (!value) return value;
  return value.charAt(0).toLocaleUpperCase('ru') + value.slice(1);
}

/** День матча по часовому поясу лиги — для группировки расписания по датам. */
export function getMatchDayInfo(value?: string | null): MatchDayInfo {
  if (!value) return { key: UNDATED_DAY_KEY, label: UNDATED_DAY_LABEL };
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return { key: UNDATED_DAY_KEY, label: UNDATED_DAY_LABEL };

  const key = matchDayKeyFormatter.format(date);
  const weekday = capitalize(matchDayWeekdayFormatter.format(date));
  const dateLabel = matchDayDateFormatter.format(date).replace(/\s*г\.$/, '');
  return { key, label: `${weekday}, ${dateLabel}` };
}

function formatCompactDateOnly(value: string, includeYear: boolean): string {
  const date = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;

  const parts = dateOnlyDayMonthFormatter.formatToParts(date);
  const day = partValue(parts, 'day');
  const month = partValue(parts, 'month').replace('.', '');
  const label = month ? `${day} ${month}` : day;

  return includeYear ? `${label} ${dateOnlyYearFormatter.format(date)}` : label;
}

const longDateOnlyFormatter = new Intl.DateTimeFormat('ru-RU', {
  timeZone: 'UTC',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

/** Дата в формате «18 марта 2004» (например, дата рождения игрока). */
export function formatDateLabel(value?: string | null): string | null {
  if (!value) return null;
  const date = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;
  return longDateOnlyFormatter.format(date);
}

export function formatSeasonRange(startDate: string, endDate: string): string {
  if (!startDate || !endDate) return '';
  const sameYear = startDate.slice(0, 4) === endDate.slice(0, 4);
  return `${formatCompactDateOnly(startDate, !sameYear)} — ${formatCompactDateOnly(endDate, true)}`;
}

/** Убирает суффикс сезона из названия турнира: «Кубок Специалистов | Осень 2026» → «Кубок Специалистов». */
export function shortTournamentName(name: string): string {
  const [head] = name.split('|');
  const trimmed = (head ?? name).trim();
  return trimmed || name;
}

export function roundLabel(type: TournamentType, round: number): string {
  switch (type) {
    case 'league':
      return `${round}-й тур`;
    case 'cup':
      // В архивных данных стадии кубка закодированы числами 95–99 (см. парсер календаря).
      if (round === 99) return 'Финал';
      if (round === 98) return '1/2 финала';
      if (round === 97) return '1/4 финала';
      if (round === 96) return 'Стыковые матчи';
      if (round === 95) return 'Матчи за места';
      return `Раунд ${round}`;
    case 'supercup':
      return 'Суперкубок';
    default:
      return `Тур ${round}`;
  }
}

export interface MatchOutcome {
  homeWon: boolean;
  awayWon: boolean;
}

export interface MatchStatusBadge {
  label: string;
  tone: 'amber' | 'red';
}

export function getMatchStatusBadge(match: Pick<MatchListItem, 'status'>): MatchStatusBadge | null {
  if (match.status === 'postponed') return { label: 'Перенесён', tone: 'amber' };
  if (match.status === 'cancelled') return { label: 'Отменён', tone: 'red' };
  return null;
}

export function getMatchOutcome(match: MatchListItem): MatchOutcome {
  if (match.status !== 'finished') return { homeWon: false, awayWon: false };

  if (match.technical_result === 'home_win') return { homeWon: true, awayWon: false };
  if (match.technical_result === 'away_win') return { homeWon: false, awayWon: true };
  if (match.technical_result === 'both_lose') return { homeWon: false, awayWon: false };

  const homePenalties = match.home_penalties;
  const awayPenalties = match.away_penalties;
  if (homePenalties != null && awayPenalties != null && homePenalties !== awayPenalties) {
    return {
      homeWon: homePenalties > awayPenalties,
      awayWon: awayPenalties > homePenalties,
    };
  }

  const homeScore = match.home_score;
  const awayScore = match.away_score;
  if (homeScore == null || awayScore == null || homeScore === awayScore) {
    return { homeWon: false, awayWon: false };
  }
  return { homeWon: homeScore > awayScore, awayWon: awayScore > homeScore };
}

export function technicalResultLabel(
  value: NonNullable<MatchListItem['technical_result']>,
): string {
  switch (value) {
    case 'home_win':
      return 'Техническая победа хозяев';
    case 'away_win':
      return 'Техническая победа гостей';
    case 'both_lose':
      return 'Техническое поражение обеим командам';
    default:
      return 'Технический результат';
  }
}

export function getTeamInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '?';

  const meaningful = words.filter((word) => {
    const upper = word.toLocaleUpperCase('ru');
    return upper !== 'ФК' && upper !== 'FC';
  });
  const source = meaningful.length > 0 ? meaningful : words;

  if (source.length > 1) {
    return source
      .slice(0, 2)
      .map((word) => Array.from(word)[0] ?? '')
      .join('')
      .toLocaleUpperCase('ru');
  }

  return Array.from(source[0]).slice(0, 2).join('').toLocaleUpperCase('ru');
}

export function formatGoalDifference(value: number): string {
  if (value > 0) return `+${value}`;
  if (value < 0) return `−${Math.abs(value)}`;
  return '0';
}

interface PlayerNameParts {
  last_name: string;
  first_name: string;
  middle_name?: string | null;
}

/** Полное ФИО игрока: «Иванов Иван Иванович». */
export function formatPlayerName(player: PlayerNameParts): string {
  return [player.last_name, player.first_name, player.middle_name].filter(Boolean).join(' ');
}

export function getPlayerInitials(lastName: string, firstName: string): string {
  const last = Array.from(lastName.trim())[0] ?? '';
  const first = Array.from(firstName.trim())[0] ?? '';
  const initials = `${last}${first}`.toLocaleUpperCase('ru');
  return initials || '?';
}

export function formatGamesCount(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} игра`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} игры`;
  return `${count} игр`;
}

export function formatMatchesCount(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} матч`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} матча`;
  return `${count} матчей`;
}

/** «1 встреча», «3 встречи», «14 встреч» — для статистики личных встреч команд. */
export function formatMeetingsCount(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} встреча`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} встречи`;
  return `${count} встреч`;
}
