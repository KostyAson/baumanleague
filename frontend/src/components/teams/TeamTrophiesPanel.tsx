import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { TeamTrophy } from '../../api/client';
import { shortTournamentName } from '../../lib/format';
import {
  sortTrophiesByRecent,
  tournamentTagClass,
  trophyPlaceLabel,
  trophyTone,
} from '../../lib/profile';
import { tournamentTypeLabel } from '../../lib/tournaments';
import { TrophyIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import '../tournaments/panels.css';
import './TeamTrophiesPanel.css';

interface TeamTrophiesPanelProps {
  trophies: TeamTrophy[];
}

/** Трофеи команды: призовые места в лигах и победы в кубке и суперкубке. */
export function TeamTrophiesPanel({ trophies }: TeamTrophiesPanelProps) {
  const sorted = useMemo(() => sortTrophiesByRecent(trophies), [trophies]);

  return (
    <section className="tournament-section" aria-labelledby="team-trophies-title">
      <SectionHeader id="team-trophies-title" title="Трофеи и достижения" />

      <div className="tournament-panel team-trophies-panel">
        {sorted.length === 0 ? (
          <p className="team-trophies-panel__empty">
            Команда пока не занимала призовых мест в турнирах лиги.
          </p>
        ) : (
          <ul className="team-trophies-list">
            {sorted.map((trophy) => (
              <li key={`${trophy.tournament_id}-${trophy.place}`} className="team-trophy">
                <span
                  className={`team-trophy__medal team-trophy__medal--${trophyTone(trophy.place)}`}
                >
                  <TrophyIcon width={17} height={17} />
                </span>
                <div className="team-trophy__body">
                  <span className="team-trophy__place">{trophyPlaceLabel(trophy.place)}</span>
                  <Link
                    to={`/tournaments/${trophy.tournament_id}`}
                    className="team-trophy__tournament"
                    title={trophy.name}
                  >
                    {shortTournamentName(trophy.name)}
                  </Link>
                  <span className="team-trophy__meta">
                    <span className={tournamentTagClass(trophy.type)}>
                      {tournamentTypeLabel(trophy.type)}
                    </span>
                    <span>{trophy.season_name}</span>
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
