import createClient from 'openapi-fetch';
import type { components, paths } from './schema';

export type HomeData = components['schemas']['HomeOut'];
export type HomeLeagueStandings = components['schemas']['HomeLeagueStandings'];
export type TeamListItem = components['schemas']['TeamListItem'];
export type MatchListItem = components['schemas']['MatchListItem'];
export type TeamRef = components['schemas']['TeamRef'];
export type TournamentType = components['schemas']['TournamentRef']['type'];
export type SeasonListItem = components['schemas']['SeasonListItem'];
export type SeasonDetail = components['schemas']['SeasonDetail'];
export type SeasonTournament = components['schemas']['SeasonTournament'];
export type TournamentDetail = components['schemas']['TournamentDetail'];
export type TournamentTeamItem = components['schemas']['TournamentTeamItem'];
export type TournamentStatus = components['schemas']['TournamentStatus'];
export type DivisionRef = components['schemas']['DivisionRef'];
export type StandingRow = components['schemas']['StandingRowOut'];
export type TournamentBracket = components['schemas']['TournamentBracket'];
export type BracketRound = components['schemas']['BracketRoundOut'];
export type BracketMatch = components['schemas']['BracketMatchOut'];
export type LeaderEntry = components['schemas']['LeaderEntry'];
export type LeaderPage = components['schemas']['Page_LeaderEntry_'];
export type PlayerRef = components['schemas']['PlayerRef'];
export type PlayerDetail = components['schemas']['PlayerDetail'];
export type PlayerListItem = components['schemas']['PlayerListItem'];
export type PlayerPage = components['schemas']['Page_PlayerListItem_'];
export type TeamSquad = components['schemas']['TeamSquad'];
export type SquadPlayer = components['schemas']['SquadPlayer'];
export type TeamDetail = components['schemas']['TeamDetail'];
export type TeamTrophy = components['schemas']['TrophyOut'];
export type TeamMatches = components['schemas']['TeamMatches'];
export type TeamTournamentStats = components['schemas']['TeamTournamentStatsOut'];
export type TeamPlayerStat = components['schemas']['TeamPlayerStatOut'];
export type PlayerStats = components['schemas']['PlayerStatsOut'];
export type PlayerStatsReport = components['schemas']['PlayerStatsReport'];
export type PlayerSeasonStats = components['schemas']['PlayerSeasonStatsOut'];
export type PlayerTournamentStats = components['schemas']['PlayerTournamentStatsOut'];
export type HistoryEvent = components['schemas']['HistoryEventOut'];
export type HistoryEventType = components['schemas']['HistoryEventType'];
/**
 * Личная награда игрока. Спецификация не описывает сезон награды отдельным полем, но если
 * API его пришлёт (`season` или `season_name`), фронтенд его покажет.
 */
export type SeasonAward = components['schemas']['SeasonAward'] & {
  season?: { id?: number; name?: string | null } | null;
  season_name?: string | null;
};
export type AwardCategory = components['schemas']['AwardCategory'];
export type MatchPage = components['schemas']['Page_MatchListItem_'];
export type MatchStatus = components['schemas']['MatchStatus'];
export type MatchOrder = components['schemas']['MatchOrder'];
export type MatchDetail = components['schemas']['MatchDetail'];
export type MatchTeamLineup = components['schemas']['MatchTeamLineup'];
export type MatchLineupPlayer = components['schemas']['MatchLineupPlayer'];
export type MatchEvent = components['schemas']['MatchEventOut'];
export type MatchEventType = components['schemas']['EventType'];
export type MatchProtocolStatus = components['schemas']['ProtocolStatus'];

export type LeaderMetric =
  | 'goals'
  | 'assists'
  | 'goal_contributions'
  | 'mvp'
  | 'clean_sheets'
  | 'yellow_cards'
  | 'red_cards'
  | 'games';

export const api = createClient<paths>({ baseUrl: '/' });

function errorMessage(error: unknown, fallback: string): string {
  if (error && typeof error === 'object' && 'detail' in error) {
    const detail = (error as { detail?: unknown }).detail;
    if (detail && typeof detail === 'object' && 'message' in detail) {
      const message = (detail as { message?: unknown }).message;
      if (typeof message === 'string' && message.trim()) return message;
    }
  }
  return fallback;
}

export async function fetchHome(): Promise<HomeData> {
  const { data, error } = await api.GET('/api/v1/home');
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить данные главной страницы'));
  }
  return data;
}

export async function fetchTeams(): Promise<TeamListItem[]> {
  const limit = 100;
  let offset = 0;
  const items: TeamListItem[] = [];

  for (;;) {
    const { data, error, response } = await api.GET('/api/v1/teams', {
      params: { query: { limit, offset } },
    });
    if (error || !data) {
      throw new Error(
        errorMessage(error, `Не удалось загрузить список команд (${response.status})`),
      );
    }
    items.push(...data.items);
    offset += data.items.length;
    if (data.items.length === 0 || offset >= data.total) break;
  }

  return items;
}

export async function fetchSeasons(): Promise<SeasonListItem[]> {
  const limit = 100;
  let offset = 0;
  const items: SeasonListItem[] = [];

  for (;;) {
    const { data, error, response } = await api.GET('/api/v1/seasons', {
      params: { query: { limit, offset } },
    });
    if (error || !data) {
      throw new Error(
        errorMessage(error, `Не удалось загрузить список сезонов (${response.status})`),
      );
    }
    items.push(...data.items);
    offset += data.items.length;
    if (data.items.length === 0 || offset >= data.total) break;
  }

  return items;
}

export async function fetchSeasonDetail(seasonId: number): Promise<SeasonDetail> {
  const { data, error } = await api.GET('/api/v1/seasons/{season_id}', {
    params: { path: { season_id: seasonId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить данные сезона'));
  }
  return data;
}

export async function fetchTournamentDetail(tournamentId: number): Promise<TournamentDetail> {
  const { data, error } = await api.GET('/api/v1/tournaments/{tournament_id}', {
    params: { path: { tournament_id: tournamentId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить данные турнира'));
  }
  return data;
}

export async function fetchTournamentStandings(tournamentId: number): Promise<StandingRow[]> {
  const { data, error } = await api.GET('/api/v1/tournaments/{tournament_id}/standings', {
    params: { path: { tournament_id: tournamentId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить турнирную таблицу'));
  }
  return data;
}

export async function fetchTournamentBracket(tournamentId: number): Promise<TournamentBracket> {
  const { data, error } = await api.GET('/api/v1/tournaments/{tournament_id}/bracket', {
    params: { path: { tournament_id: tournamentId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить сетку турнира'));
  }
  return data;
}

export async function fetchTournamentLeaders(
  tournamentId: number,
  metric: LeaderMetric,
  limit = 5,
): Promise<LeaderEntry[]> {
  const { data, error } = await api.GET('/api/v1/stats/leaders', {
    params: { query: { metric, tournament: tournamentId, limit, offset: 0 } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить статистику турнира'));
  }
  return data.items;
}

export async function fetchTournamentMatches(tournamentId: number): Promise<MatchListItem[]> {
  const limit = 100;
  let offset = 0;
  const items: MatchListItem[] = [];

  for (;;) {
    const { data, error } = await api.GET('/api/v1/matches', {
      params: {
        query: { tournament: tournamentId, order: 'asc', limit, offset },
      },
    });
    if (error || !data) {
      throw new Error(errorMessage(error, 'Не удалось загрузить матчи турнира'));
    }
    items.push(...data.items);
    offset += data.items.length;
    if (data.items.length === 0 || offset >= data.total) break;
  }

  return items;
}

export interface MatchesQueryParams {
  season?: number | null;
  tournament?: number | null;
  team?: number | null;
  status?: MatchStatus | null;
  order?: MatchOrder;
  limit?: number;
  offset?: number;
}

/** Расписание и результаты матчей с фильтрами (`GET /matches`). */
export async function fetchMatchesPage(params: MatchesQueryParams = {}): Promise<MatchPage> {
  const { data, error } = await api.GET('/api/v1/matches', {
    params: {
      query: {
        season: params.season ?? undefined,
        tournament: params.tournament ?? undefined,
        team: params.team ?? undefined,
        status: params.status ?? undefined,
        order: params.order ?? 'asc',
        limit: params.limit ?? 20,
        offset: params.offset ?? 0,
      },
    },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить расписание матчей'));
  }
  return data;
}

const MATCHES_PAGE_LIMIT = 100;

/** Все матчи по фильтрам: API отдаёт не больше 100 за запрос, поэтому страницы выгружаются подряд. */
export async function fetchAllMatches(
  params: Omit<MatchesQueryParams, 'limit' | 'offset'> = {},
): Promise<MatchListItem[]> {
  let offset = 0;
  const items: MatchListItem[] = [];

  for (;;) {
    const page = await fetchMatchesPage({ ...params, limit: MATCHES_PAGE_LIMIT, offset });
    items.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || offset >= page.total) break;
  }

  return items;
}

/** Протокол матча: команды, счёт, составы, события, судьи и MVP (`GET /matches/{id}`). */
export async function fetchMatchDetail(matchId: number): Promise<MatchDetail> {
  const { data, error } = await api.GET('/api/v1/matches/{match_id}', {
    params: { path: { match_id: matchId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить протокол матча'));
  }
  return data;
}

export async function fetchPlayer(playerId: number): Promise<PlayerDetail> {
  const { data, error } = await api.GET('/api/v1/players/{player_id}', {
    params: { path: { player_id: playerId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить данные игрока'));
  }
  return data;
}

export interface StatsTableRow {
  player: PlayerRef;
  team: TeamRef | null;
  games: number;
  goals: number;
  assists: number;
  goal_contributions: number;
  goals_per_game: number;
  yellow_cards: number;
  red_cards: number;
  mvp: number;
  clean_sheets: number;
}

/**
 * Показатели, которые отдаёт `/stats/leaders`. «Гол + пас» не запрашиваем — он равен сумме
 * голов и передач, а «голы за матч» считаем из голов и игр.
 */
const STATS_FETCH_METRICS = [
  'games',
  'goals',
  'assists',
  'mvp',
  'clean_sheets',
  'yellow_cards',
  'red_cards',
] as const;

type StatsFetchMetric = (typeof STATS_FETCH_METRICS)[number];

const LEADERS_PAGE_LIMIT = 100;
const LEADERS_CONCURRENCY = 6;

async function mapLimited<T, R>(
  items: T[],
  limit: number,
  worker: (item: T, index: number) => Promise<R>,
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let nextIndex = 0;

  async function run() {
    for (;;) {
      const index = nextIndex;
      nextIndex += 1;
      if (index >= items.length) return;
      results[index] = await worker(items[index], index);
    }
  }

  const workers = Array.from({ length: Math.min(limit, items.length) }, () => run());
  await Promise.all(workers);
  return results;
}

async function fetchLeaderPage(
  metric: StatsFetchMetric,
  seasonId: number | null,
  tournamentId: number | null,
  offset: number,
): Promise<LeaderPage> {
  const { data, error } = await api.GET('/api/v1/stats/leaders', {
    params: {
      query: {
        metric,
        season: seasonId ?? undefined,
        tournament: tournamentId ?? undefined,
        limit: LEADERS_PAGE_LIMIT,
        offset,
      },
    },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить статистику игроков'));
  }
  return data;
}

/**
 * Полная таблица статистики игроков за сезон или турнир.
 *
 * Публичное API отдаёт рейтинги по одному показателю (`/stats/leaders`), поэтому таблица
 * собирается из рейтингов по всем показателям: строки объединяются по игроку, нулевые
 * показатели остаются нулями. Запросы страниц рейтингов идут с ограниченной параллельностью.
 */
export async function fetchStatsTable(
  seasonId: number | null,
  tournamentId: number | null,
): Promise<StatsTableRow[]> {
  const firstPages = await mapLimited(
    [...STATS_FETCH_METRICS],
    STATS_FETCH_METRICS.length,
    (metric) => fetchLeaderPage(metric, seasonId, tournamentId, 0),
  );

  const entriesByMetric = new Map<StatsFetchMetric, LeaderEntry[]>();
  const tasks: { metric: StatsFetchMetric; offset: number }[] = [];

  STATS_FETCH_METRICS.forEach((metric, index) => {
    const page = firstPages[index];
    entriesByMetric.set(metric, [...page.items]);
    for (let offset = page.items.length; offset < page.total; offset += LEADERS_PAGE_LIMIT) {
      tasks.push({ metric, offset });
    }
  });

  const restPages = await mapLimited(tasks, LEADERS_CONCURRENCY, (task) =>
    fetchLeaderPage(task.metric, seasonId, tournamentId, task.offset),
  );

  restPages.forEach((page, index) => {
    const list = entriesByMetric.get(tasks[index].metric);
    if (list) list.push(...page.items);
  });

  const rowsById = new Map<number, StatsTableRow>();

  const ensureRow = (entry: LeaderEntry): StatsTableRow => {
    const existing = rowsById.get(entry.player.id);
    if (existing) {
      if (!existing.team && entry.team) existing.team = entry.team;
      if (entry.games > existing.games) existing.games = entry.games;
      return existing;
    }

    const row: StatsTableRow = {
      player: entry.player,
      team: entry.team ?? null,
      games: entry.games,
      goals: 0,
      assists: 0,
      goal_contributions: 0,
      goals_per_game: 0,
      yellow_cards: 0,
      red_cards: 0,
      mvp: 0,
      clean_sheets: 0,
    };
    rowsById.set(entry.player.id, row);
    return row;
  };

  for (const metric of STATS_FETCH_METRICS) {
    const entries = entriesByMetric.get(metric) ?? [];
    for (const entry of entries) {
      const row = ensureRow(entry);
      if (metric === 'games') {
        row.games = Math.max(row.games, entry.value);
      } else {
        row[metric] = entry.value;
      }
    }
  }

  const rows = Array.from(rowsById.values());
  for (const row of rows) {
    row.goal_contributions = row.goals + row.assists;
    row.goals_per_game = row.games > 0 ? Math.round((row.goals / row.games) * 100) / 100 : 0;
  }
  return rows;
}

export interface PlayersQueryParams {
  search?: string;
  freeAgent?: boolean;
  limit?: number;
  offset?: number;
}

export async function fetchPlayersPage(params: PlayersQueryParams = {}): Promise<PlayerPage> {
  const search = params.search?.trim();
  const { data, error } = await api.GET('/api/v1/players', {
    params: {
      query: {
        search: search ? search : undefined,
        free_agent: params.freeAgent ? true : undefined,
        limit: params.limit ?? 30,
        offset: params.offset ?? 0,
      },
    },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить список игроков'));
  }
  return data;
}

/** Заявка команды на сезон: используется для фильтра игроков по сезону и турниру. */
export async function fetchTeamSquad(teamId: number, seasonId: number | null): Promise<TeamSquad> {
  const { data, error } = await api.GET('/api/v1/teams/{team_id}/squad', {
    params: { path: { team_id: teamId }, query: { season: seasonId ?? undefined } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить заявку команды'));
  }
  return data;
}

export async function fetchTeamDetail(teamId: number): Promise<TeamDetail> {
  const { data, error } = await api.GET('/api/v1/teams/{team_id}', {
    params: { path: { team_id: teamId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить профиль команды'));
  }
  return data;
}

export async function fetchTeamMatches(
  teamId: number,
  limit = 5,
  seasonId: number | null = null,
): Promise<TeamMatches> {
  const { data, error } = await api.GET('/api/v1/teams/{team_id}/matches', {
    params: {
      path: { team_id: teamId },
      query: { limit, season: seasonId ?? undefined },
    },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить матчи команды'));
  }
  return data;
}

export async function fetchTeamTournamentStats(
  teamId: number,
  tournamentId: number,
  limit = 5,
): Promise<TeamTournamentStats> {
  const { data, error } = await api.GET(
    '/api/v1/teams/{team_id}/tournaments/{tournament_id}/stats',
    {
      params: {
        path: { team_id: teamId, tournament_id: tournamentId },
        query: { limit },
      },
    },
  );
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить статистику команды в турнире'));
  }
  return data;
}

export async function fetchPlayerStats(playerId: number): Promise<PlayerStatsReport> {
  const { data, error } = await api.GET('/api/v1/players/{player_id}/stats', {
    params: { path: { player_id: playerId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить статистику игрока'));
  }
  return data;
}

export async function fetchPlayerMatches(
  playerId: number,
  limit = 10,
  offset = 0,
): Promise<MatchPage> {
  const { data, error } = await api.GET('/api/v1/players/{player_id}/matches', {
    params: { path: { player_id: playerId }, query: { limit, offset } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить матчи игрока'));
  }
  return data;
}

export async function fetchPlayerHistory(playerId: number): Promise<HistoryEvent[]> {
  const { data, error } = await api.GET('/api/v1/players/{player_id}/history', {
    params: { path: { player_id: playerId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить историю перемещений игрока'));
  }
  return data;
}
