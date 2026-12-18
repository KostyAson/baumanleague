import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { TeamListItem } from '../../api/client';
import { ChevronRightIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { TeamLogo } from '../ui/TeamLogo';
import './TeamsStrip.css';

interface TeamsStripProps {
  teams: TeamListItem[];
}

export function TeamsStrip({ teams }: TeamsStripProps) {
  const sortedTeams = useMemo(
    () => [...teams].sort((a, b) => a.name.localeCompare(b.name, 'ru')),
    [teams],
  );

  if (sortedTeams.length === 0) return null;

  return (
    <section className="home-teams" aria-labelledby="home-teams-title">
      <div className="container">
        <SectionHeader
          id="home-teams-title"
          title="Команды лиги"
          linkTo="/participants"
          linkLabel="Все участники"
        />

        <div className="home-teams__scroller">
          <ul className="home-teams__grid">
            {sortedTeams.map((team) => {
              const short =
                team.short_name && team.short_name !== team.name ? team.short_name : null;

              return (
                <li key={team.id}>
                  <Link to={`/teams/${team.id}`} className="team-tile" title={team.name}>
                    <TeamLogo name={team.name} logoUrl={team.logo_url} size="lg" />
                    <span className="team-tile__body">
                      <span className="team-tile__name">{team.name}</span>
                      {short ? <span className="team-tile__short">{short}</span> : null}
                    </span>
                    <ChevronRightIcon className="team-tile__arrow" width={16} height={16} />
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </section>
  );
}
