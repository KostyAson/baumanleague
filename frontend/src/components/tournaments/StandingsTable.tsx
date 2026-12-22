import { Link } from 'react-router-dom';
import type { StandingRow } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { formatGoalDifference } from '../../lib/format';
import { BallIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import './panels.css';
import './StandingsTable.css';

interface StandingsTableProps {
  rows: StandingRow[] | undefined;
  loading: boolean;
  errorText: string | null;
  onRetry: () => void;
  fetching: boolean;
  logos: TeamLogoMap;
}

type ColumnKey =
  | 'pos'
  | 'team'
  | 'played'
  | 'won'
  | 'drawn'
  | 'lost'
  | 'goals_for'
  | 'goals_against'
  | 'goal_difference'
  | 'points'
  | 'form';

const DESKTOP_COLUMNS: ColumnKey[] = [
  'pos',
  'team',
  'played',
  'won',
  'drawn',
  'lost',
  'goals_for',
  'goals_against',
  'goal_difference',
  'points',
  'form',
];

/** На телефоне сразу после команды идут игры, разница и очки; остальное — по прокрутке. */
const MOBILE_COLUMNS: ColumnKey[] = [
  'pos',
  'team',
  'played',
  'goal_difference',
  'points',
  'won',
  'drawn',
  'lost',
  'goals_for',
  'goals_against',
  'form',
];

interface ColumnMeta {
  label: string;
  title?: string;
  className: string;
}

const COLUMNS: Record<ColumnKey, ColumnMeta> = {
  pos: { label: '#', className: 'full-standings__pos' },
  team: { label: 'Команда', className: 'full-standings__team' },
  played: { label: 'И', title: 'Игры', className: 'full-standings__num' },
  won: { label: 'В', title: 'Победы', className: 'full-standings__num' },
  drawn: { label: 'Н', title: 'Ничьи', className: 'full-standings__num' },
  lost: { label: 'П', title: 'Поражения', className: 'full-standings__num' },
  goals_for: { label: 'З', title: 'Забитые мячи', className: 'full-standings__num' },
  goals_against: {
    label: 'Пр',
    title: 'Пропущенные мячи',
    className: 'full-standings__num',
  },
  goal_difference: {
    label: '±',
    title: 'Разница мячей',
    className: 'full-standings__num',
  },
  points: {
    label: 'О',
    title: 'Очки',
    className: 'full-standings__num full-standings__points',
  },
  form: { label: 'Форма', className: 'full-standings__form' },
};

function podiumClass(position: number): string {
  if (position === 1) return 'is-first';
  if (position === 2) return 'is-second';
  if (position === 3) return 'is-third';
  return '';
}

function formLetter(form: string): string {
  if (form === 'W') return 'В';
  if (form === 'D') return 'Н';
  return 'П';
}

function formWord(form: string): string {
  if (form === 'W') return 'Победа';
  if (form === 'D') return 'Ничья';
  return 'Поражение';
}

function HeaderCell({ column }: { column: ColumnKey }) {
  const meta = COLUMNS[column];

  if (column === 'pos') {
    return (
      <th scope="col" className={meta.className}>
        <span className="sr-only">Место</span>
        <span aria-hidden="true">#</span>
      </th>
    );
  }

  return (
    <th scope="col" className={meta.className}>
      {meta.title ? <abbr title={meta.title}>{meta.label}</abbr> : meta.label}
    </th>
  );
}

function BodyCell({
  column,
  row,
  logos,
}: {
  column: ColumnKey;
  row: StandingRow;
  logos: TeamLogoMap;
}) {
  const meta = COLUMNS[column];

  if (column === 'pos') {
    const podium = podiumClass(row.position);
    return (
      <td className={meta.className}>
        <span className={`full-standings__place${podium ? ` ${podium}` : ''}`}>{row.position}</span>
      </td>
    );
  }

  if (column === 'team') {
    return (
      <th scope="row" className={meta.className}>
        <Link
          to={`/teams/${row.team.id}`}
          className="full-standings__team-link"
          title={row.team.name}
        >
          <TeamLogo name={row.team.name} logoUrl={logos.get(row.team.id)} size="sm" />
          <span className="full-standings__team-name">{row.team.name}</span>
        </Link>
      </th>
    );
  }

  if (column === 'form') {
    return (
      <td className={meta.className}>
        {row.form.length > 0 ? (
          <span
            className="form-dots"
            role="img"
            aria-label={`Форма: ${row.form.map(formWord).join(', ')}`}
          >
            {row.form.map((form, index) => (
              <span
                key={`${form}-${index}`}
                className={`form-dot form-dot--${form.toLowerCase()}`}
                title={formWord(form)}
                aria-hidden="true"
              >
                {formLetter(form)}
              </span>
            ))}
          </span>
        ) : (
          <span className="full-standings__muted">—</span>
        )}
      </td>
    );
  }

  if (column === 'goal_difference') {
    const diffClass =
      row.goal_difference > 0 ? ' is-positive' : row.goal_difference < 0 ? ' is-negative' : '';
    return (
      <td className={`${meta.className} full-standings__diff${diffClass}`}>
        {formatGoalDifference(row.goal_difference)}
      </td>
    );
  }

  return <td className={meta.className}>{row[column]}</td>;
}

interface StandingsTableViewProps {
  columns: ColumnKey[];
  rows: StandingRow[];
  logos: TeamLogoMap;
}

function StandingsTableView({ columns, rows, logos }: StandingsTableViewProps) {
  return (
    <div className="full-standings__scroll">
      <table className="table full-standings">
        <caption className="sr-only">Турнирная таблица</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <HeaderCell key={column} column={column} />
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const podium = podiumClass(row.position);
            return (
              <tr key={row.team.id} className={podium || undefined}>
                {columns.map((column) => (
                  <BodyCell key={column} column={column} row={row} logos={logos} />
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function StandingsTable({
  rows,
  loading,
  errorText,
  onRetry,
  fetching,
  logos,
}: StandingsTableProps) {
  const list = rows ?? [];
  const started = list.some((row) => row.played > 0);

  let content;

  if (loading) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка турнирной таблицы…</span>
      </div>
    );
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<BallIcon width={22} height={22} />}
        title="Не удалось загрузить таблицу"
        titleAs="h3"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={onRetry}
            disabled={fetching}
          >
            <RefreshIcon width={15} height={15} />
            {fetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorText}</p>
      </StatePanel>
    );
  } else if (list.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<BallIcon width={22} height={22} />}
        title="Таблица пока не сформирована"
        titleAs="h3"
      >
        <p>Команды ещё не заявлены в этот турнир или матчи ещё не сыграны.</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="tournament-panel full-standings-panel">
        <div className="full-standings__desktop">
          <StandingsTableView columns={DESKTOP_COLUMNS} rows={list} logos={logos} />
        </div>
        <div className="full-standings__mobile">
          <StandingsTableView columns={MOBILE_COLUMNS} rows={list} logos={logos} />
        </div>
        {!started ? (
          <p className="tournament-panel__hint">Команды ещё не провели ни одного матча.</p>
        ) : null}
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="tournament-standings-title">
      <SectionHeader id="tournament-standings-title" title="Турнирная таблица" />
      {content}
    </section>
  );
}
