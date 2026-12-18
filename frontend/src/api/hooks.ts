import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchHome, fetchTeams, type TeamListItem } from './client';

export type TeamLogoMap = Map<number, string>;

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
