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
export type PlayerRef = components['schemas']['PlayerRef'];
export type PlayerDetail = components['schemas']['PlayerDetail'];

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

export async function fetchPlayer(playerId: number): Promise<PlayerDetail> {
  const { data, error } = await api.GET('/api/v1/players/{player_id}', {
    params: { path: { player_id: playerId } },
  });
  if (error || !data) {
    throw new Error(errorMessage(error, 'Не удалось загрузить данные игрока'));
  }
  return data;
}
