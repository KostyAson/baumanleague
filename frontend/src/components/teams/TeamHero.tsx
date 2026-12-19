import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { TeamDetail } from '../../api/client';
import { usePlayerPhotos } from '../../api/hooks';
import { formatPlayerName } from '../../lib/format';
import { ChevronRightIcon, TrophyIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { TeamLogo } from '../ui/TeamLogo';
import './TeamHero.css';

interface TeamHeroProps {
  team: TeamDetail;
}

/** Шапка профиля команды: название, логотип, дивизион, капитан и трофеи. */
export function TeamHero({ team }: TeamHeroProps) {
  const captain = team.captain;
  const captainIds = useMemo(() => (captain ? [captain.id] : []), [captain]);
  const photos = usePlayerPhotos(captainIds);
  const shortName = team.short_name && team.short_name !== team.name ? team.short_name : null;
  const captainName = captain ? formatPlayerName(captain) : null;

  return (
    <section className="team-hero" aria-labelledby="team-title">
      <div className="container">
        <div className="team-hero__panel">
          <div className="team-hero__main">
            <div className="team-hero__top">
              <Link to="/participants" className="team-hero__back">
                <ChevronRightIcon width={13} height={13} />
                Все команды
              </Link>
              <span className="team-hero__eyebrow">Профиль команды</span>
            </div>

            <h1 id="team-title" className="team-hero__title">
              {team.name}
            </h1>

            <div className="team-hero__meta">
              {team.division ? (
                <span className="team-hero__chip team-hero__chip--division">
                  <span className="team-hero__chip-dot" aria-hidden="true" />
                  Дивизион {team.division.level} · {team.division.name}
                </span>
              ) : null}
              {shortName ? <span className="team-hero__chip">{shortName}</span> : null}
              {team.trophies.length > 0 ? (
                <span className="team-hero__chip">
                  <TrophyIcon width={13} height={13} />
                  Трофеев: {team.trophies.length}
                </span>
              ) : null}
            </div>

            <div className="team-hero__actions">
              <Link to={`/matches?team=${team.id}`} className="button button--primary">
                Календарь команды
              </Link>
              <Link to={`/statistics?team=${team.id}`} className="button button--outline">
                Статистика команды
              </Link>
            </div>
          </div>

          <div className="team-hero__side">
            <div className="team-hero__crest">
              <TeamLogo
                name={team.name}
                logoUrl={team.logo_url}
                size="lg"
                className="team-hero__logo"
              />
            </div>

            {captain && captainName ? (
              <Link
                to={`/players/${captain.id}`}
                className="team-hero__captain"
                title={captainName}
              >
                <span className="team-hero__captain-label">Капитан команды</span>
                <span className="team-hero__captain-row">
                  <PlayerAvatar
                    lastName={captain.last_name}
                    firstName={captain.first_name}
                    photoUrl={photos.get(captain.id)}
                    size="md"
                  />
                  <span className="team-hero__captain-name">{captainName}</span>
                  <ChevronRightIcon width={14} height={14} className="team-hero__captain-arrow" />
                </span>
              </Link>
            ) : null}
          </div>
        </div>
      </div>
    </section>
  );
}
