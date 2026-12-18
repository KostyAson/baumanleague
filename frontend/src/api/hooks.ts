import { useMemo } from 'react';
import { useQueries, useQuery } from '@tanstack/react-query';
import {
  fetchHome,
  fetchPlayer,
  fetchSeasonDetail,
  fetchSeasons,
  fetchTeams,
  fetchTournamentBracket,
  fetchTournamentDetail,
  fetchTournamentLeaders,
  fetchTournamentMatches,
  fetchTournamentStandings,
  type LeaderMetric,
  type PlayerDetail,
  type TeamListItem,
} from './client';

export type TeamLogoMap = Map<number, string>;
export type PlayerPhotoMap = Map<number, string>;

const EMPTY_TEAMS: TeamListItem[] = [];

export function useHomeQuery() {
  return useQuery({
    queryKey: ['home'],
    queryFn: fetchHome,
  });
}

/**
 * Справочник команд и карта логотипов: в ответе `/home` команды представлены кратко
 * (`TeamRef`), без `logo_url`, поэтому один раз загружаем справочник команд.
 * Ошибка справочника не должна ломать главную: в этом случае покажем монограммы.
 */
export function useTeamsDirectory() {
  const teamsQuery = useQuery({
    queryKey: ['teams', 'logos'],
    queryFn: fetchTeams,
    staleTime: 10 * 60_000,
    retry: 1,
  });

  const teams = teamsQuery.data ?? EMPTY_TEAMS;

  const logos = useMemo(() => {
    const logos: TeamLogoMap = new Map();
    for (const team of teams) {
      if (team.logo_url) logos.set(team.id, team.logo_url);
    }
    return logos;
  }, [teams]);

  return {
    teams,
    logos,
    isReady: teamsQuery.isSuccess,
  };
}

export function useSeasonsQuery() {
  return useQuery({
    queryKey: ['seasons'],
    queryFn: fetchSeasons,
    staleTime: 10 * 60_000,
  });
}

export function useSeasonDetailQuery(seasonId: number | null) {
  return useQuery({
    queryKey: ['season', seasonId],
    queryFn: () => {
      if (seasonId == null) throw new Error('Сезон не выбран');
      return fetchSeasonDetail(seasonId);
    },
    enabled: seasonId != null,
  });
}

export function useTournamentDetailQuery(tournamentId: number | null) {
  return useQuery({
    queryKey: ['tournament', tournamentId],
    queryFn: () => {
      if (tournamentId == null) throw new Error('Турнир не выбран');
      return fetchTournamentDetail(tournamentId);
    },
    enabled: tournamentId != null,
  });
}

export function useTournamentStandingsQuery(tournamentId: number | null, enabled: boolean) {
  return useQuery({
    queryKey: ['tournament', tournamentId, 'standings'],
    queryFn: () => {
      if (tournamentId == null) throw new Error('Турнир не выбран');
      return fetchTournamentStandings(tournamentId);
    },
    enabled: tournamentId != null && enabled,
  });
}

export function useTournamentBracketQuery(tournamentId: number | null, enabled: boolean) {
  return useQuery({
    queryKey: ['tournament', tournamentId, 'bracket'],
    queryFn: () => {
      if (tournamentId == null) throw new Error('Турнир не выбран');
      return fetchTournamentBracket(tournamentId);
    },
    enabled: tournamentId != null && enabled,
  });
}

export function useTournamentLeadersQuery(
  tournamentId: number | null,
  metric: LeaderMetric,
  limit = 5,
) {
  return useQuery({
    queryKey: ['tournament', tournamentId, 'leaders', metric, limit],
    queryFn: () => {
      if (tournamentId == null) throw new Error('Турнир не выбран');
      return fetchTournamentLeaders(tournamentId, metric, limit);
    },
    enabled: tournamentId != null,
  });
}

export function useTournamentMatchesQuery(tournamentId: number | null) {
  return useQuery({
    queryKey: ['tournament', tournamentId, 'matches'],
    queryFn: () => {
      if (tournamentId == null) throw new Error('Турнир не выбран');
      return fetchTournamentMatches(tournamentId);
    },
    enabled: tournamentId != null,
  });
}

/**
 * Фото игроков для компактных списков (лидеры турнира): у `PlayerRef` нет `photo_url`,
 * поэтому догружаем карточки только для видимых игроков. Ошибка не ломает список — останутся
 * инициалы.
 */
export function usePlayerPhotos(playerIds: number[]) {
  const uniqueIds = useMemo(() => Array.from(new Set(playerIds)), [playerIds]);
  const results = useQueries({
    queries: uniqueIds.map((playerId) => ({
      queryKey: ['player', playerId],
      queryFn: () => fetchPlayer(playerId),
      staleTime: 10 * 60_000,
    })),
  });

  return useMemo(() => {
    const photos: PlayerPhotoMap = new Map();
    for (const result of results) {
      const detail: PlayerDetail | undefined = result.data;
      if (detail?.photo_url) photos.set(detail.id, detail.photo_url);
    }
    return photos;
  }, [results]);
}
