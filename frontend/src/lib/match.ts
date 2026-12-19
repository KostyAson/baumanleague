import type {
  MatchDetail,
  MatchEvent,
  MatchEventType,
  MatchLineupPlayer,
  MatchListItem,
  MatchProtocolStatus,
  MatchStatus,
  MatchTeamLineup,
  PlayerRef,
  TeamRef,
} from '../api/client';

/** Сторона матча: хозяева — слева на таймлайне событий, гости — справа. */
export type MatchSide = 'home' | 'away';

/** Тон оформления события: задаёт цвет метки и акцентной полосы карточки. */
export type MatchEventTone = 'goal' | 'penalty' | 'own' | 'yellow' | 'second_yellow' | 'red';

/** Событие матча с готовой стороной и тоном оформления. */
export interface MatchEventItem {
  /** В API у события нет id, поэтому ключ списка — порядковый номер события. */
  key: string;
  event: MatchEvent;
  side: MatchSide;
  tone: MatchEventTone;
}

function eventTone(type: MatchEventType): MatchEventTone {
  switch (type) {
    case 'goal':
      return 'goal';
    case 'penalty_goal':
      return 'penalty';
    case 'own_goal':
      return 'own';
    case 'yellow':
      return 'yellow';
    case 'second_yellow':
      return 'second_yellow';
    case 'red':
      return 'red';
    default:
      return 'goal';
  }
}

/** Сторона матча, за которую указана команда события. */
export function matchSideOfTeam(
  team: TeamRef,
  homeTeam: TeamRef | null,
  awayTeam: TeamRef | null,
): MatchSide {
  if (awayTeam && team.id === awayTeam.id && (!homeTeam || team.id !== homeTeam.id)) return 'away';
  return 'home';
}

/** События матча в порядке API (по минуте, затем по id) со стороной и тоном. */
export function buildMatchEvents(
  match: Pick<MatchDetail, 'events' | 'home_team' | 'away_team'>,
): MatchEventItem[] {
  const home = match.home_team ?? null;
  const away = match.away_team ?? null;
  return match.events.map((event, index) => ({
    key: `event-${index}`,
    event,
    side: matchSideOfTeam(event.team, home, away),
    tone: eventTone(event.type),
  }));
}

export function eventTypeLabel(type: MatchEventType): string {
  switch (type) {
    case 'goal':
      return 'Гол';
    case 'penalty_goal':
      return 'Гол с пенальти';
    case 'own_goal':
      return 'Автогол';
    case 'yellow':
      return 'Жёлтая карточка';
    case 'second_yellow':
      return 'Вторая жёлтая';
    case 'red':
      return 'Красная карточка';
    default:
      return 'Событие';
  }
}

/** Минута события в виде «12'»; если минута не указана — прочерк. */
export function formatEventMinute(minute: number | null | undefined): string {
  if (minute == null) return '—';
  return `${minute}'`;
}

/** Номер на футболке для показа: в архивных протоколах 0 означает «номер не указан». */
export function shirtNumberToShow(number: number | null | undefined): number | null {
  if (number == null || number <= 0) return null;
  return number;
}

/** Порядок игроков в составе: вратарь, затем по номерам, затем по алфавиту. */
export function sortLineupPlayers(players: MatchLineupPlayer[]): MatchLineupPlayer[] {
  return [...players].sort((a, b) => {
    if (a.is_goalkeeper !== b.is_goalkeeper) return a.is_goalkeeper ? -1 : 1;

    const numberA = shirtNumberToShow(a.shirt_number);
    const numberB = shirtNumberToShow(b.shirt_number);
    if (numberA != null && numberB != null && numberA !== numberB) return numberA - numberB;
    if (numberA != null && numberB == null) return -1;
    if (numberA == null && numberB != null) return 1;

    const lastDiff = a.player.last_name.localeCompare(b.player.last_name, 'ru');
    if (lastDiff !== 0) return lastDiff;
    const firstDiff = a.player.first_name.localeCompare(b.player.first_name, 'ru');
    if (firstDiff !== 0) return firstDiff;
    return a.player.id - b.player.id;
  });
}

export interface MatchLineupView {
  team: TeamRef;
  players: MatchLineupPlayer[];
}

/**
 * Составы в порядке «хозяева — гости». Команда без внесённого состава остаётся в списке
 * с пустым составом — панель покажет подсказку вместо списка игроков.
 */
export function buildLineupViews(
  match: Pick<MatchDetail, 'lineups' | 'home_team' | 'away_team'>,
): MatchLineupView[] {
  const byTeam = new Map<number, MatchLineupPlayer[]>();
  for (const lineup of match.lineups) byTeam.set(lineup.team.id, lineup.players);

  const views: MatchLineupView[] = [];
  const seen = new Set<number>();
  for (const team of [match.home_team ?? null, match.away_team ?? null]) {
    if (!team || seen.has(team.id)) continue;
    seen.add(team.id);
    views.push({ team, players: sortLineupPlayers(byTeam.get(team.id) ?? []) });
  }
  return views;
}

export interface MatchLineupEntry {
  team: TeamRef;
  entry: MatchLineupPlayer;
}

/** Игрок состава вместе с его командой: нужен, чтобы показать команду MVP матча. */
export function findLineupEntry(
  lineups: MatchTeamLineup[],
  player: PlayerRef | null | undefined,
): MatchLineupEntry | null {
  if (!player) return null;
  for (const lineup of lineups) {
    const entry = lineup.players.find((item) => item.player.id === player.id);
    if (entry) return { team: lineup.team, entry };
  }
  return null;
}

/** Все игроки протокола: составы, события, ассистенты и MVP — для догрузки фото. */
export function collectMatchPlayerIds(match: MatchDetail): number[] {
  const ids = new Set<number>();
  for (const lineup of match.lineups) {
    for (const entry of lineup.players) ids.add(entry.player.id);
  }
  for (const event of match.events) {
    ids.add(event.player.id);
    if (event.assist) ids.add(event.assist.id);
  }
  if (match.mvp) ids.add(match.mvp.id);
  return Array.from(ids);
}

/** Заполнена ли серия пенальти (в кубке и суперкубке при ничьей). */
export function hasPenalties(
  match: Pick<MatchDetail, 'home_penalties' | 'away_penalties'>,
): boolean {
  return match.home_penalties != null && match.away_penalties != null;
}

export function matchStatusLabel(status: MatchStatus): string {
  switch (status) {
    case 'scheduled':
      return 'Запланирован';
    case 'postponed':
      return 'Перенесён';
    case 'finished':
      return 'Завершён';
    case 'cancelled':
      return 'Отменён';
    default:
      return 'Статус неизвестен';
  }
}

export function protocolStatusLabel(status: MatchProtocolStatus): string {
  return status === 'closed' ? 'Закрыт' : 'Открыт';
}

/** Подпись вместо отсутствующей команды: в кубке соперник может быть ещё не определён. */
export function missingTeamLabel(status: MatchStatus): string {
  if (status === 'cancelled') return 'Без соперника';
  if (status === 'finished') return 'Команда не определена';
  return 'Уточняется';
}

/* --- Личные встречи команд --- */

/** Итог очной встречи с точки зрения пары команд: победа первой, второй, ничья или без победителя. */
export type MeetingOutcome = 'teamA' | 'teamB' | 'draw' | 'none';

function winnerOutcome(
  teamId: number | undefined,
  teamAId: number,
  teamBId: number,
): MeetingOutcome {
  if (teamId === teamAId) return 'teamA';
  if (teamId === teamBId) return 'teamB';
  return 'none';
}

/**
 * Итог встречи по протоколу: технический результат, серия пенальти или счёт. Матч с техническим
 * поражением обеим командам и матч без счёта остаются без победителя.
 */
export function getMeetingOutcome(
  match: MatchListItem,
  teamAId: number,
  teamBId: number,
): MeetingOutcome {
  const homeId = match.home_team?.id;
  const awayId = match.away_team?.id;
  if (match.status !== 'finished' || homeId == null || awayId == null) return 'none';
  if (match.technical_result === 'both_lose') return 'none';
  if (match.technical_result === 'home_win') return winnerOutcome(homeId, teamAId, teamBId);
  if (match.technical_result === 'away_win') return winnerOutcome(awayId, teamAId, teamBId);

  if (
    match.home_penalties != null &&
    match.away_penalties != null &&
    match.home_penalties !== match.away_penalties
  ) {
    const winnerId = match.home_penalties > match.away_penalties ? homeId : awayId;
    return winnerOutcome(winnerId, teamAId, teamBId);
  }

  if (match.home_score == null || match.away_score == null) return 'none';
  if (match.home_score === match.away_score) return 'draw';
  return winnerOutcome(match.home_score > match.away_score ? homeId : awayId, teamAId, teamBId);
}

export interface HeadToHeadStats {
  /** Всего очных встреч. */
  total: number;
  winsA: number;
  winsB: number;
  draws: number;
  /** Матчи без победителя: техническое поражение обеим командам или отсутствие счёта. */
  bothLose: number;
}

/** Сводка личных встреч: победы каждой команды, ничьи и матчи без победителя. */
export function summarizeMeetings(
  meetings: MatchListItem[],
  teamAId: number,
  teamBId: number,
): HeadToHeadStats {
  const stats: HeadToHeadStats = {
    total: meetings.length,
    winsA: 0,
    winsB: 0,
    draws: 0,
    bothLose: 0,
  };
  for (const meeting of meetings) {
    const outcome = getMeetingOutcome(meeting, teamAId, teamBId);
    if (outcome === 'teamA') stats.winsA += 1;
    else if (outcome === 'teamB') stats.winsB += 1;
    else if (outcome === 'draw') stats.draws += 1;
    else stats.bothLose += 1;
  }
  return stats;
}

function scheduledTime(value?: string | null): number {
  if (!value) return Number.NEGATIVE_INFINITY;
  const time = new Date(value).getTime();
  return Number.isNaN(time) ? Number.NEGATIVE_INFINITY : time;
}

/** Очные завершённые матчи двух команд от новых к старым. */
export function selectHeadToHeadMatches(
  matches: MatchListItem[],
  teamAId: number,
  teamBId: number,
): MatchListItem[] {
  const isBetweenTeams = (meeting: MatchListItem) => {
    const homeId = meeting.home_team?.id;
    const awayId = meeting.away_team?.id;
    if (homeId == null || awayId == null) return false;
    return (homeId === teamAId && awayId === teamBId) || (homeId === teamBId && awayId === teamAId);
  };

  return matches
    .filter((meeting) => meeting.status === 'finished' && isBetweenTeams(meeting))
    .sort((a, b) => {
      const timeDiff = scheduledTime(b.scheduled_at) - scheduledTime(a.scheduled_at);
      if (timeDiff !== 0) return timeDiff;
      return b.id - a.id;
    });
}
