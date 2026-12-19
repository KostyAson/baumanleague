import { useMemo } from 'react';
import { keepPreviousData, useQueries, useQuery } from '@tanstack/react-query';
import { sortTeamsByName } from '../lib/filters';
import { sortSeasonTournaments } from '../lib/tournaments';
import {
  fetchAllMatches,
  fetchHome,
  fetchMatchDetail,
  fetchPlayer,
  fetchPlayerHistory,
  fetchPlayerMatches,
  fetchPlayerStats,
  fetchPlayersPage,
  fetchSeasonDetail,
  fetchSeasons,
  fetchStatsTable,
  fetchTeamDetail,
  fetchTeamMatches,
  fetchTeamSquad,
  fetchTeamTournamentStats,
  fetchTeams,
  fetchTournamentBracket,
  fetchTournamentDetail,
  fetchTournamentLeaders,
  fetchTournamentMatches,
  fetchTournamentStandings,
  type MatchesQueryParams,
  type PlayerDetail,
  type LeaderMetric,
  type SeasonListItem,
  type SeasonTournament,
  type TeamListItem,
  type TeamRef,
  type TeamTournamentStats,
  type TournamentDetail,
  type PlayerRef,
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
    isPending: teamsQuery.isPending,
    isError: teamsQuery.isError,
    isFetching: teamsQuery.isFetching,
    error: teamsQuery.error,
    refetch: teamsQuery.refetch,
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

/** Полная таблица статистики игроков за сезон или турнир (собирается из рейтингов). */
export function useStatsTableQuery(seasonId: number | null, tournamentId: number | null) {
  return useQuery({
    queryKey: ['stats', 'table', seasonId, tournamentId],
    queryFn: () => fetchStatsTable(seasonId, tournamentId),
    enabled: seasonId != null || tournamentId != null,
    staleTime: 5 * 60_000,
  });
}

export interface PlayersListParams {
  search: string;
  freeAgent: boolean;
  limit: number;
  offset: number;
  enabled?: boolean;
}

export function usePlayersQuery(params: PlayersListParams) {
  return useQuery({
    queryKey: ['players', 'list', params.search, params.freeAgent, params.limit, params.offset],
    queryFn: () => fetchPlayersPage(params),
    enabled: params.enabled ?? true,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });
}

/**
 * Сезон турнира по его id: нужен, когда на страницу пришли по ссылке `?tournament=<id>` без
 * сезона (кнопки «Полная статистика» в турнире). Сезоны проверяются по порядку — обычно нужный
 * оказывается первым, поэтому лишних запросов нет.
 */
export function useTournamentSeasonId(
  tournamentId: number | null,
  seasons: SeasonListItem[],
): number | null {
  const query = useQuery({
    queryKey: ['tournament-season', tournamentId, seasons.map((season) => season.id).join(',')],
    queryFn: async () => {
      if (tournamentId == null) return null;
      for (const season of seasons) {
        const detail = await fetchSeasonDetail(season.id);
        if (detail.tournaments.some((tournament) => tournament.id === tournamentId)) {
          return season.id;
        }
      }
      return null;
    },
    enabled: tournamentId != null && seasons.length > 0,
    staleTime: 10 * 60_000,
  });

  return query.data ?? null;
}

export interface ParticipatingTeamsResult {
  teams: TeamRef[];
  isLoading: boolean;
  isError: boolean;
  refetch: () => void;
}

/**
 * Команды-участницы сезона: объединение участников всех турниров сезона. Используется, когда
 * сезон выбран, а конкретный турнир — нет.
 */
export function useSeasonParticipatingTeams(
  seasonId: number | null,
  tournaments: SeasonTournament[] | undefined,
  enabled: boolean,
): ParticipatingTeamsResult {
  const list = enabled && seasonId != null ? (tournaments ?? []) : [];
  const results = useQueries({
    queries: list.map((tournament) => ({
      queryKey: ['tournament', tournament.id],
      queryFn: () => fetchTournamentDetail(tournament.id),
      staleTime: 10 * 60_000,
    })),
  });

  const teams = useMemo(() => {
    const map = new Map<number, TeamRef>();
    for (const result of results) {
      for (const item of result.data?.teams ?? []) {
        if (!map.has(item.team.id)) map.set(item.team.id, item.team);
      }
    }
    return sortTeamsByName(Array.from(map.values()));
  }, [results]);

  return {
    teams,
    isLoading: list.length > 0 && results.some((result) => result.isPending),
    isError: results.some((result) => result.isError),
    refetch: () => {
      void Promise.all(results.map((result) => result.refetch()));
    },
  };
}

export interface SeasonSquadPlayer {
  player: PlayerRef;
  photo_url: string | null;
  birth_date: string | null;
  shirt_number: number | null;
}

export interface SeasonSquadsResult {
  players: SeasonSquadPlayer[];
  isLoading: boolean;
  isError: boolean;
  refetch: () => void;
}

/**
 * Игроки сезона (или турнира через его команды): объединение заявок команд на сезон
 * (`GET /teams/{id}/squad?season=`). Нужно для фильтра списка игроков по сезону и турниру —
 * публичный `/players` таких фильтров не поддерживает.
 */
export function useSeasonSquads(
  seasonId: number | null,
  teams: { id: number }[],
  enabled: boolean,
): SeasonSquadsResult {
  const queries = useMemo(() => {
    if (!enabled || seasonId == null) return [];
    const activeSeasonId = seasonId;
    return teams.map((team) => ({
      queryKey: ['team-squad', team.id, activeSeasonId],
      queryFn: () => fetchTeamSquad(team.id, activeSeasonId),
      staleTime: 5 * 60_000,
    }));
  }, [enabled, seasonId, teams]);

  const results = useQueries({ queries });

  const players = useMemo(() => {
    const map = new Map<number, SeasonSquadPlayer>();
    for (const result of results) {
      for (const entry of result.data?.players ?? []) {
        if (map.has(entry.player.id)) continue;
        map.set(entry.player.id, {
          player: entry.player,
          photo_url: entry.photo_url ?? null,
          birth_date: entry.birth_date ?? null,
          shirt_number: entry.shirt_number ?? null,
        });
      }
    }

    return Array.from(map.values()).sort((a, b) => {
      const lastDiff = a.player.last_name.localeCompare(b.player.last_name, 'ru');
      if (lastDiff !== 0) return lastDiff;
      const firstDiff = a.player.first_name.localeCompare(b.player.first_name, 'ru');
      if (firstDiff !== 0) return firstDiff;
      return a.player.id - b.player.id;
    });
  }, [results]);

  return {
    players,
    isLoading: queries.length > 0 && results.some((result) => result.isPending),
    isError: results.some((result) => result.isError),
    refetch: () => {
      void Promise.all(results.map((result) => result.refetch()));
    },
  };
}

/* --- Профили команд и игроков --- */

export function useTeamDetailQuery(teamId: number | null) {
  return useQuery({
    queryKey: ['team', teamId],
    queryFn: () => {
      if (teamId == null) throw new Error('Команда не выбрана');
      return fetchTeamDetail(teamId);
    },
    enabled: teamId != null,
  });
}

/**
 * Заявка команды на сезон. Если сезон не передан, API отдаёт текущий — так страница команды
 * открывается без ожидания справочника сезонов.
 */
export function useTeamSquadQuery(teamId: number | null, seasonId: number | null) {
  return useQuery({
    queryKey: ['team-squad', teamId, seasonId],
    queryFn: () => {
      if (teamId == null) throw new Error('Команда не выбрана');
      return fetchTeamSquad(teamId, seasonId);
    },
    enabled: teamId != null,
  });
}

export function useTeamMatchesQuery(teamId: number | null, limit = 5) {
  return useQuery({
    queryKey: ['team', teamId, 'matches', limit],
    queryFn: () => {
      if (teamId == null) throw new Error('Команда не выбрана');
      return fetchTeamMatches(teamId, limit);
    },
    enabled: teamId != null,
  });
}

export interface MatchesListParams extends Omit<MatchesQueryParams, 'limit' | 'offset'> {
  enabled?: boolean;
}

/** Расписание и результаты матчей: сразу все матчи по фильтрам (без пагинации). */
export function useMatchesQuery(params: MatchesListParams) {
  return useQuery({
    queryKey: [
      'matches',
      'list',
      params.season ?? null,
      params.tournament ?? null,
      params.team ?? null,
      params.status ?? null,
      params.order ?? 'asc',
    ],
    queryFn: () =>
      fetchAllMatches({
        season: params.season,
        tournament: params.tournament,
        team: params.team,
        status: params.status,
        order: params.order,
      }),
    enabled: params.enabled ?? true,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  });
}

/** Протокол матча: страница матча с составами, событиями, судьями и MVP. */
export function useMatchDetailQuery(matchId: number | null) {
  return useQuery({
    queryKey: ['match', matchId],
    queryFn: () => {
      if (matchId == null) throw new Error('Матч не выбран');
      return fetchMatchDetail(matchId);
    },
    enabled: matchId != null,
  });
}

export function usePlayerDetailQuery(playerId: number | null) {
  return useQuery({
    queryKey: ['player', playerId],
    queryFn: () => {
      if (playerId == null) throw new Error('Игрок не выбран');
      return fetchPlayer(playerId);
    },
    enabled: playerId != null,
  });
}

export function usePlayerStatsQuery(playerId: number | null) {
  return useQuery({
    queryKey: ['player', playerId, 'stats'],
    queryFn: () => {
      if (playerId == null) throw new Error('Игрок не выбран');
      return fetchPlayerStats(playerId);
    },
    enabled: playerId != null,
  });
}

export function usePlayerMatchesQuery(playerId: number | null, limit: number, offset: number) {
  return useQuery({
    queryKey: ['player', playerId, 'matches', limit, offset],
    queryFn: () => {
      if (playerId == null) throw new Error('Игрок не выбран');
      return fetchPlayerMatches(playerId, limit, offset);
    },
    enabled: playerId != null,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });
}

export function usePlayerHistoryQuery(playerId: number | null) {
  return useQuery({
    queryKey: ['player', playerId, 'history'],
    queryFn: () => {
      if (playerId == null) throw new Error('Игрок не выбран');
      return fetchPlayerHistory(playerId);
    },
    enabled: playerId != null,
  });
}

export interface TeamSeasonTournamentEntry {
  tournament: TournamentDetail;
  stats: TeamTournamentStats | undefined;
}

export interface TeamSeasonTournamentsResult {
  items: TeamSeasonTournamentEntry[];
  isLoading: boolean;
  isFetching: boolean;
  isError: boolean;
  refetch: () => void;
}

/**
 * Турниры сезона, в которых участвует команда, вместе с её статистикой в них
 * (`GET /teams/{id}/tournaments/{tournament_id}/stats`).
 *
 * Сначала загружаются турниры сезона и их участники, затем статистика — только по тем турнирам,
 * где команда действительно заявлена. Карточки показываются после загрузки всех блоков, поэтому
 * частично заполненные карточки не мелькают.
 */
export function useTeamSeasonTournaments(
  teamId: number | null,
  seasonId: number | null,
): TeamSeasonTournamentsResult {
  const seasonQuery = useSeasonDetailQuery(seasonId);
  const seasonTournaments = useMemo(
    () => sortSeasonTournaments(seasonQuery.data?.tournaments ?? []),
    [seasonQuery.data],
  );

  const detailResults = useQueries({
    queries: seasonTournaments.map((tournament) => ({
      queryKey: ['tournament', tournament.id],
      queryFn: () => fetchTournamentDetail(tournament.id),
      staleTime: 10 * 60_000,
      enabled: teamId != null,
    })),
  });

  const participating = useMemo(() => {
    if (teamId == null) return [];
    return detailResults
      .map((result) => result.data)
      .filter(
        (tournament): tournament is TournamentDetail =>
          tournament != null && tournament.teams.some((entry) => entry.team.id === teamId),
      );
  }, [detailResults, teamId]);

  const statsResults = useQueries({
    queries: participating.map((tournament) => ({
      queryKey: ['team-tournament-stats', teamId, tournament.id],
      queryFn: () => {
        if (teamId == null) throw new Error('Команда не выбрана');
        return fetchTeamTournamentStats(teamId, tournament.id);
      },
      staleTime: 5 * 60_000,
      enabled: teamId != null,
    })),
  });

  const items = useMemo(
    () =>
      participating.map((tournament, index) => ({
        tournament,
        stats: statsResults[index]?.data,
      })),
    [participating, statsResults],
  );

  const detailsPending =
    teamId != null &&
    seasonTournaments.length > 0 &&
    detailResults.some((result) => result.isPending);
  const statsPending =
    teamId != null && participating.length > 0 && statsResults.some((result) => result.isPending);

  return {
    items,
    isLoading: seasonQuery.isPending || detailsPending || statsPending,
    isFetching:
      teamId != null &&
      (seasonQuery.isFetching ||
        detailResults.some((result) => result.isFetching) ||
        statsResults.some((result) => result.isFetching)),
    isError:
      teamId != null &&
      (seasonQuery.isError ||
        detailResults.some((result) => result.isError) ||
        statsResults.some((result) => result.isError)),
    refetch: () => {
      void seasonQuery.refetch();
      void Promise.all(detailResults.map((result) => result.refetch()));
      void Promise.all(statsResults.map((result) => result.refetch()));
    },
  };
}
