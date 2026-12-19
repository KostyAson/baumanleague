import { Link } from 'react-router-dom';
import type { SeasonAward, TeamTrophy } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { shortTournamentName } from '../../lib/format';
import {
  awardCategoryLabel,
  awardSeasonLabel,
  formatAutoAwardValue,
  sortTrophiesByRecent,
  tournamentTagClass,
  trophyPlaceLabel,
  trophyTone,
} from '../../lib/profile';
import { tournamentTypeLabel } from '../../lib/tournaments';
import { StarIcon, TrophyIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { TeamLogo } from '../ui/TeamLogo';
import '../tournaments/panels.css';
import './PlayerHonoursPanel.css';

interface PlayerHonoursPanelProps {
  titles: TeamTrophy[];
  awards: SeasonAward[];
  logos: TeamLogoMap;
}

/** Титулы (призовые места команд игрока) и личные награды игрока. */
export function PlayerHonoursPanel({ titles, awards, logos }: PlayerHonoursPanelProps) {
  const sortedTitles = sortTrophiesByRecent(titles);

  return (
    <section className="tournament-section" aria-labelledby="player-honours-title">
      <SectionHeader id="player-honours-title" title="Титулы и награды" />

      <div className="tournament-panel player-honours-panel">
        {sortedTitles.length === 0 && awards.length === 0 ? (
          <p className="player-honours__empty">Титулов и личных наград пока нет.</p>
        ) : null}

        {sortedTitles.length > 0 ? (
          <div className="player-honours__group">
            <h3 className="player-honours__group-title">Титулы</h3>
            <ul className="player-honours__list">
              {sortedTitles.map((title) => (
                <li key={`${title.tournament_id}-${title.place}`} className="player-honour">
                  <span
                    className={`player-honour__icon player-honour__icon--${trophyTone(title.place)}`}
                  >
                    <TrophyIcon width={16} height={16} />
                  </span>
                  <div className="player-honour__body">
                    <span className="player-honour__title">{trophyPlaceLabel(title.place)}</span>
                    <Link
                      to={`/tournaments/${title.tournament_id}`}
                      className="player-honour__link"
                      title={title.name}
                    >
                      {shortTournamentName(title.name)}
                    </Link>
                    <span className="player-honour__meta">
                      <span className={tournamentTagClass(title.type)}>
                        {tournamentTypeLabel(title.type)}
                      </span>
                      <span>{title.season_name}</span>
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {awards.length > 0 ? (
          <div className="player-honours__group">
            <h3 className="player-honours__group-title">Личные награды</h3>
            <ul className="player-honours__list">
              {awards.map((award, index) => {
                const isAuto = award.source === 'auto';
                const title = isAuto
                  ? award.category
                    ? awardCategoryLabel(award.category)
                    : 'Личная награда'
                  : (award.award_type ?? 'Личная награда');
                const value = isAuto
                  ? formatAutoAwardValue(award.category, award.value, award.games)
                  : null;
                const seasonLabel = awardSeasonLabel(award);
                const hasMeta = Boolean(seasonLabel || award.tournament || award.team);

                return (
                  <li
                    key={`${award.source}-${award.tournament?.id ?? 'none'}-${
                      award.category ?? award.award_type ?? 'award'
                    }-${index}`}
                    className="player-honour"
                  >
                    <span className="player-honour__icon player-honour__icon--star">
                      <StarIcon width={16} height={16} />
                    </span>
                    <div className="player-honour__body">
                      <span className="player-honour__title">{title}</span>
                      {value ? <span className="player-honour__value">{value}</span> : null}
                      {hasMeta ? (
                        <span className="player-honour__meta">
                          {seasonLabel ? (
                            <span className="player-honour__season">{seasonLabel}</span>
                          ) : null}
                          {award.tournament ? (
                            <Link
                              to={`/tournaments/${award.tournament.id}`}
                              className="player-honour__link"
                              title={award.tournament.name}
                            >
                              {shortTournamentName(award.tournament.name)}
                            </Link>
                          ) : null}
                          {award.team ? (
                            <Link
                              to={`/teams/${award.team.id}`}
                              className="player-honour__team"
                              title={award.team.name}
                            >
                              <TeamLogo
                                name={award.team.name}
                                logoUrl={logos.get(award.team.id)}
                                size="xs"
                              />
                              <span>{award.team.name}</span>
                            </Link>
                          ) : null}
                        </span>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : null}
      </div>
    </section>
  );
}
