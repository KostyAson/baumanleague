import createClient from 'openapi-fetch';
import type { components, paths } from './schema';

export type HomeData = components['schemas']['HomeOut'];
export type HomeLeagueStandings = components['schemas']['HomeLeagueStandings'];
export type TeamListItem = components['schemas']['TeamListItem'];
export type MatchListItem = components['schemas']['MatchListItem'];
export type TeamRef = components['schemas']['TeamRef'];
export type TournamentType = components['schemas']['TournamentRef']['type'];
export type SeasonListItem = components['schemas']['SeasonListItem'];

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
