import type { TeamRef } from '../api/client';

/** Положительный целочисленный идентификатор из query-параметра адреса. */
export function parsePositiveInt(value: string | null | undefined): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

/** Команды по алфавиту — для выпадающих списков и справочников. */
export function sortTeamsByName<T extends Pick<TeamRef, 'name'>>(teams: T[]): T[] {
  return [...teams].sort((a, b) => a.name.localeCompare(b.name, 'ru'));
}

/** Команда в справочнике участников: логотип уже разрешён по общей карте логотипов. */
export interface DirectoryTeam {
  id: number;
  name: string;
  short_name: string;
  logoUrl: string | null;
}
