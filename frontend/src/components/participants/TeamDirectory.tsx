import { Link } from 'react-router-dom';
import type { DirectoryTeam } from '../../lib/filters';
import { ChevronRightIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './TeamDirectory.css';

interface TeamDirectoryProps {
  teams: DirectoryTeam[];
}

export function TeamDirectory({ teams }: TeamDirectoryProps) {
  return (
    <ul className="team-directory">
      {teams.map((team) => {
        const short = team.short_name && team.short_name !== team.name ? team.short_name : null;

        return (
          <li key={team.id} className="team-directory__item">
            <Link to={`/teams/${team.id}`} className="participant-team" title={team.name}>
              <TeamLogo name={team.name} logoUrl={team.logoUrl} size="lg" />
              <span className="participant-team__body">
                <span className="participant-team__name">{team.name}</span>
                {short ? <span className="participant-team__short">{short}</span> : null}
              </span>
              <ChevronRightIcon className="participant-team__arrow" width={16} height={16} />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
