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

function podiumClass(position: number): string {
  if (position === 1) return 'is-first';
  if (position === 2) return 'is-second';
  if (position === 3) return 'is-third';
  return '';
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
        <div className="standings-card__heading">
          <span className="standings-card__code" aria-hidden="true">
            {heading.code}
          </span>
          <div className="standings-card__titles">
            <h3 id={titleId} className="standings-card__title" title={heading.title}>
              <Link
                to={`/tournaments/${league.tournament.id}`}
                className="standings-card__title-link"
                aria-label={league.tournament.name}
              >
                {heading.title}
              </Link>
            </h3>
            <p className="standings-card__label">{heading.label}</p>
          </div>
        </div>
      </header>

      {rows.length === 0 ? (
        <p className="standings-card__empty">Таблица пока не сформирована.</p>
      ) : (
        <div className="standings-card__scroll">
          <table className="standings-table">
            <caption className="sr-only">{tableName}</caption>
            <thead>
              <tr>
                <th scope="col" className="col-pos">
                  <span className="sr-only">Место</span>
                  <span aria-hidden="true">#</span>
                </th>
                <th scope="col" className="col-team">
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
                const podium = podiumClass(row.position);
                const diffClass =
                  row.goal_difference > 0
                    ? ' is-positive'
                    : row.goal_difference < 0
                      ? ' is-negative'
                      : '';
                const placeClasses = ['standings-table__place'];
                if (podium) placeClasses.push(podium);

                return (
                  <tr key={row.team.id} className={podium || undefined}>
                    <td className="col-pos">
                      <span className={placeClasses.join(' ')}>{row.position}</span>
                    </td>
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
          className="standings-card__more"
          aria-label={`Перейти к турниру: ${league.tournament.name}`}
        >
          Перейти к турниру
          <ArrowRightIcon width={15} height={15} />
        </Link>
      </div>
    </article>
  );
}
