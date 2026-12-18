import { Link } from 'react-router-dom';
import type { TournamentDetail } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { shortTournamentName } from '../../lib/format';
import {
  getTournamentHeading,
  getTournamentSeasonLabel,
  tournamentFormatLabel,
  tournamentStatusLabel,
  tournamentTypeLabel,
} from '../../lib/tournaments';
import { ChevronRightIcon, TrophyIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './TournamentHero.css';

interface TournamentHeroProps {
  tournament: TournamentDetail;
  logos: TeamLogoMap;
}

export function TournamentHero({ tournament, logos }: TournamentHeroProps) {
  const heading = getTournamentHeading(tournament);
  const seasonLabel = getTournamentSeasonLabel(tournament.name);
  const winner = tournament.winner;
  const status = tournament.status;
  const title = shortTournamentName(tournament.name);

  return (
    <section
      className={`tournament-hero tournament-hero--${heading.tone}`}
      aria-labelledby="tournament-title"
    >
      <div className="container">
        <div className="tournament-hero__panel">
          <div className="tournament-hero__main">
            <div className="tournament-hero__top">
              <Link to="/tournaments" className="tournament-hero__back">
                <ChevronRightIcon width={13} height={13} />
                Все турниры
              </Link>
              <span className="tournament-hero__type">{tournamentTypeLabel(tournament.type)}</span>
            </div>

            <h1 id="tournament-title" className="tournament-hero__title">
              {title}
            </h1>

            <div className="tournament-hero__meta">
              <span className={`tournament-hero__status tournament-hero__status--${status}`}>
                <span className="tournament-hero__status-dot" aria-hidden="true" />
                {tournamentStatusLabel(status)}
              </span>
              {seasonLabel ? <span className="tournament-hero__chip">{seasonLabel}</span> : null}
              {tournament.division ? (
                <span className="tournament-hero__chip">
                  Дивизион {tournament.division.level} · {tournament.division.name}
                </span>
              ) : null}
              <span className="tournament-hero__chip">{tournamentFormatLabel(tournament)}</span>
              <span className="tournament-hero__chip">Команд: {tournament.teams.length}</span>
            </div>

            <div className="tournament-hero__actions">
              <Link to={`/matches?tournament=${tournament.id}`} className="button button--primary">
                Полный календарь
              </Link>
              <Link
                to={`/statistics?tournament=${tournament.id}`}
                className="button button--outline"
              >
                Полная статистика
              </Link>
            </div>
          </div>

          <div className="tournament-hero__side">
            {winner ? (
              <Link
                to={`/teams/${winner.id}`}
                className="tournament-hero__winner"
                aria-label={`Победитель турнира: ${winner.name}`}
              >
                <span className="tournament-hero__winner-head">
                  <TrophyIcon width={17} height={17} />
                  Победитель
                </span>
                <span className="tournament-hero__winner-team">
                  <TeamLogo name={winner.name} logoUrl={logos.get(winner.id)} size="lg" />
                  <span className="tournament-hero__winner-name">{winner.name}</span>
                </span>
              </Link>
            ) : (
              <div className="tournament-hero__emblem" aria-hidden="true">
                <span className="tournament-hero__emblem-code">{heading.code}</span>
                <span className="tournament-hero__emblem-label">{heading.label}</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
