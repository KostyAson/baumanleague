import { useId } from 'react';
import { Link } from 'react-router-dom';
import type { HomeLeagueStandings } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { formatGoalDifference } from '../../lib/format';
import { getStandingsHeading } from '../../lib/standings';
import { ArrowRightIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './StandingsCard.css';

interface StandingsCardProps {
  league: HomeLeagueStandings;
  logos: TeamLogoMap;
}

export function StandingsCard({ league, logos }: StandingsCardProps) {
  const titleId = useId();
  const heading = getStandingsHeading(league);
  const rows = league.standings.slice(0, 5);
  const started = rows.some((row) => row.played > 0);
  const tableName = `${heading.title} — турнирная таблица`;

  return (
    <article className="standings-card" aria-labelledby={titleId}>
      <header className="standings-card__head">
        <div className="standings-card__titles">
          <h3 id={titleId} className="standings-card__title" title={heading.title}>
            <Link to={`/tournaments/${league.tournament.id}`} aria-label={league.tournament.name}>
              {heading.title}
            </Link>
          </h3>
          <p className="standings-card__label">{heading.label}</p>
        </div>
      </header>

      {rows.length === 0 ? (
        <p className="standings-card__empty">Таблица пока не сформирована.</p>
      ) : (
        <div className="standings-card__scroll">
          <table className="table standings-table">
            <caption className="sr-only">{tableName}</caption>
            <thead>
              <tr>
                <th scope="col" className="col-pos">
                  <span className="sr-only">Место</span>
                  <span aria-hidden="true">#</span>
                </th>
                <th scope="col" className="col-team is-text">
                  Команда
                </th>
                <th scope="col" className="col-num">
                  <abbr title="Игры">И</abbr>
                </th>
                <th scope="col" className="col-num">
                  <abbr title="Разница мячей">±</abbr>
                </th>
                <th scope="col" className="col-num col-points">
                  <abbr title="Очки">О</abbr>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const diffClass =
                  row.goal_difference > 0
                    ? ' is-positive'
                    : row.goal_difference < 0
                      ? ' is-negative'
                      : '';

                return (
                  <tr key={row.team.id} className={row.position <= 3 ? 'is-top' : undefined}>
                    <td className="col-pos">{row.position}</td>
                    <th scope="row" className="col-team">
                      <Link
                        to={`/teams/${row.team.id}`}
                        className="standings-table__team-link"
                        title={row.team.name}
                      >
                        <TeamLogo name={row.team.name} logoUrl={logos.get(row.team.id)} size="sm" />
                        <span className="standings-table__team-name">{row.team.name}</span>
                      </Link>
                    </th>
                    <td className="col-num">{row.played}</td>
                    <td className={`col-num standings-table__diff${diffClass}`}>
                      {formatGoalDifference(row.goal_difference)}
                    </td>
                    <td className="col-num col-points standings-table__points">{row.points}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {rows.length > 0 && !started ? (
        <p className="standings-card__hint">Команды ещё не провели ни одного матча.</p>
      ) : null}

      <div className="standings-card__foot">
        <Link
          to={`/tournaments/${league.tournament.id}`}
          className="text-link"
          aria-label={`Перейти к турниру: ${league.tournament.name}`}
        >
          Перейти к турниру
          <ArrowRightIcon width={14} height={14} />
        </Link>
      </div>
    </article>
  );
}
