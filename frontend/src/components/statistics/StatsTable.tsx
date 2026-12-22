import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { StatsTableRow } from '../../api/client';
import { usePlayerPhotos, type TeamLogoMap } from '../../api/hooks';
import { formatPlayerName } from '../../lib/format';
import { STATS_COLUMNS, formatStatValue, type StatsSort, type StatsSortKey } from '../../lib/stats';
import { ArrowDownIcon, ArrowUpIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { TeamLogo } from '../ui/TeamLogo';
import './StatsTable.css';

interface StatsTableProps {
  rows: StatsTableRow[];
  startIndex: number;
  sort: StatsSort;
  onSort: (key: StatsSortKey) => void;
  logos: TeamLogoMap;
}

export function StatsTable({ rows, startIndex, sort, onSort, logos }: StatsTableProps) {
  const playerIds = useMemo(() => rows.map((row) => row.player.id), [rows]);
  const photos = usePlayerPhotos(playerIds);

  return (
    <div className="stats-table__scroll">
      <table className="table stats-table">
        <caption className="sr-only">Статистика игроков</caption>
        <thead>
          <tr>
            <th scope="col" className="stats-table__place">
              <span className="sr-only">Место в таблице</span>
              <span aria-hidden="true">#</span>
            </th>
            <th scope="col" className="stats-table__player">
              Игрок
            </th>
            <th scope="col" className="stats-table__team">
              Команда
            </th>
            {STATS_COLUMNS.map((column) => {
              const active = sort.key === column.key;
              const direction = active ? sort.dir : 'desc';
              return (
                <th
                  key={column.key}
                  scope="col"
                  className={`stats-table__num stats-table__sort-cell${active ? ' is-sorted' : ''}`}
                  aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}
                >
                  <button
                    type="button"
                    className="stats-table__sort"
                    title={`Сортировать по показателю «${column.title}»`}
                    onClick={() => onSort(column.key)}
                  >
                    <span className="stats-table__sort-icon" aria-hidden="true">
                      {direction === 'asc' ? (
                        <ArrowUpIcon width={11} height={11} />
                      ) : (
                        <ArrowDownIcon width={11} height={11} />
                      )}
                    </span>
                    <abbr title={column.title}>{column.label}</abbr>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const name = formatPlayerName(row.player);
            return (
              <tr key={row.player.id}>
                <td className="stats-table__place">
                  <span className="stats-table__place-value">{startIndex + index + 1}</span>
                </td>
                <th scope="row" className="stats-table__player">
                  <Link
                    to={`/players/${row.player.id}`}
                    className="stats-table__player-link"
                    title={name}
                  >
                    <PlayerAvatar
                      lastName={row.player.last_name}
                      firstName={row.player.first_name}
                      photoUrl={photos.get(row.player.id)}
                      size="sm"
                    />
                    <span className="stats-table__player-name">{name}</span>
                  </Link>
                </th>
                <td className="stats-table__team">
                  {row.team ? (
                    <Link
                      to={`/teams/${row.team.id}`}
                      className="stats-table__team-link"
                      title={row.team.name}
                    >
                      <TeamLogo name={row.team.name} logoUrl={logos.get(row.team.id)} size="xs" />
                      <span className="stats-table__team-name">{row.team.name}</span>
                    </Link>
                  ) : (
                    <span className="stats-table__muted">Без команды</span>
                  )}
                </td>
                {STATS_COLUMNS.map((column) => (
                  <td
                    key={column.key}
                    className={`stats-table__num${
                      sort.key === column.key ? ' stats-table__num--active' : ''
                    }`}
                  >
                    {formatStatValue(column.key, row[column.key])}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
