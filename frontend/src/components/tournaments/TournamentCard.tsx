import { Link } from 'react-router-dom';
import type { SeasonTournament } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import {
  getTournamentHeading,
  tournamentFormatLabel,
  tournamentStatusLabel,
} from '../../lib/tournaments';
import { ArrowRightIcon, TrophyIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './TournamentCard.css';

interface TournamentCardProps {
  tournament: SeasonTournament;
  logos: TeamLogoMap;
}

export function TournamentCard({ tournament, logos }: TournamentCardProps) {
  const heading = getTournamentHeading(tournament);
  const winner = tournament.winner;
  const status = tournament.status;

  return (
    <article className={`tournament-card tournament-card--${heading.tone}`}>
      <header className="tournament-card__head">
        <span className="tournament-card__code" aria-hidden="true">
          {heading.code}
        </span>
        <div className="tournament-card__titles">
          <h2 className="tournament-card__title">
            <Link to={`/tournaments/${tournament.id}`} title={tournament.name}>
              {heading.title}
            </Link>
          </h2>
          <p className="tournament-card__label">{heading.label}</p>
        </div>
        <span className={`status-badge status-badge--${status}`}>
          <span className="status-badge__dot" aria-hidden="true" />
          {tournamentStatusLabel(status)}
        </span>
      </header>

      <p className="tournament-card__format">{tournamentFormatLabel(tournament)}</p>

      {winner ? (
        <div className="tournament-card__winner">
          <TrophyIcon width={16} height={16} />
          <span className="tournament-card__winner-label">Победитель</span>
          <Link
            to={`/teams/${winner.id}`}
            className="tournament-card__winner-team"
            title={winner.name}
          >
            <TeamLogo name={winner.name} logoUrl={logos.get(winner.id)} size="sm" />
            <span className="tournament-card__winner-name">{winner.name}</span>
          </Link>
        </div>
      ) : null}

      <div className="tournament-card__foot">
        <Link
          to={`/tournaments/${tournament.id}`}
          className="tournament-card__more"
          aria-label={`Открыть турнир: ${tournament.name}`}
        >
          Открыть турнир
          <ArrowRightIcon width={15} height={15} />
        </Link>
      </div>
    </article>
  );
}
