import { Link } from 'react-router-dom';
import type { TournamentTeamItem } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { ChevronRightIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { TeamLogo } from '../ui/TeamLogo';
import './panels.css';
import './TournamentTeams.css';

interface TournamentTeamsProps {
  teams: TournamentTeamItem[];
  logos: TeamLogoMap;
}

export function TournamentTeams({ teams, logos }: TournamentTeamsProps) {
  if (teams.length === 0) return null;

  return (
    <section className="tournament-section" aria-labelledby="tournament-teams-title">
      <SectionHeader id="tournament-teams-title" title={`Участники турнира (${teams.length})`} />

      <ul className="tournament-teams">
        {teams.map((entry) => {
          const { team, seed, has_bye: hasBye } = entry;
          const metaParts: string[] = [];
          if (seed != null) metaParts.push(`Посев ${seed}`);
          if (hasBye) metaParts.push('Без игры');

          return (
            <li key={team.id} className="tournament-teams__item">
              <Link to={`/teams/${team.id}`} className="tournament-team" title={team.name}>
                <TeamLogo name={team.name} logoUrl={logos.get(team.id)} size="md" />
                <span className="tournament-team__body">
                  <span className="tournament-team__name">{team.name}</span>
                  {metaParts.length > 0 ? (
                    <span className="tournament-team__meta">{metaParts.join(' · ')}</span>
                  ) : null}
                </span>
                <ChevronRightIcon className="tournament-team__arrow" width={15} height={15} />
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
