import type { HomeLeagueStandings } from '../api/client';
import { shortTournamentName } from './format';

function normalize(value: string): string {
  return value.trim().toLocaleLowerCase('ru').replace(/\s+/g, ' ');
}

/** Основной турнир дивизиона, а не дополнительный (например, стыковой матч с тем же дивизионом). */
export function isDivisionLeague(league: HomeLeagueStandings): boolean {
  const division = league.division;
  if (!division) return false;
  return normalize(shortTournamentName(league.tournament.name)) === normalize(division.name);
}

export interface StandingsHeading {
  title: string;
  label: string;
  code: string;
}

export function getStandingsHeading(league: HomeLeagueStandings): StandingsHeading {
  const division = league.division;
  if (division && isDivisionLeague(league)) {
    return {
      title: division.name,
      label: `Дивизион ${division.level}`,
      code: `D${division.level}`,
    };
  }

  return {
    title: shortTournamentName(league.tournament.name),
    label: division?.name ?? 'Турнир',
    code: 'ТУР',
  };
}

/** Сначала лиги дивизионов по уровню, затем остальные турниры по названию. */
export function sortHomeStandings(items: HomeLeagueStandings[]): HomeLeagueStandings[] {
  return [...items].sort((a, b) => {
    const aMain = isDivisionLeague(a);
    const bMain = isDivisionLeague(b);
    if (aMain !== bMain) return aMain ? -1 : 1;
    if (aMain && bMain) {
      const diff = (a.division?.level ?? 99) - (b.division?.level ?? 99);
      if (diff !== 0) return diff;
    }
    return a.tournament.name.localeCompare(b.tournament.name, 'ru');
  });
}
