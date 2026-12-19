import { Link } from 'react-router-dom';
import type { PlayerDetail } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { formatDateLabel, formatPlayerName } from '../../lib/format';
import { ChevronRightIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { TeamLogo } from '../ui/TeamLogo';
import './PlayerHero.css';

interface PlayerHeroProps {
  player: PlayerDetail;
  logos: TeamLogoMap;
}

/** Шапка профиля игрока: фото, ФИО, дата рождения, легионерство, капитанство и текущая команда. */
export function PlayerHero({ player, logos }: PlayerHeroProps) {
  const name = formatPlayerName(player);
  const birth = formatDateLabel(player.birth_date);
  const team = player.team;
  const captainOf = player.captain_of;

  return (
    <section className="player-hero" aria-labelledby="player-title">
      <div className="container">
        <div className="player-hero__panel">
          <div className="player-hero__photo">
            <PlayerAvatar
              lastName={player.last_name}
              firstName={player.first_name}
              photoUrl={player.photo_url}
              size="lg"
              className="player-hero__avatar"
            />
          </div>

          <div className="player-hero__main">
            <div className="player-hero__top">
              <Link to="/participants?view=players" className="player-hero__back">
                <ChevronRightIcon width={13} height={13} />
                Все игроки
              </Link>
              <span className="player-hero__eyebrow">Профиль игрока</span>
            </div>

            <h1 id="player-title" className="player-hero__title">
              {name}
            </h1>

            <div className="player-hero__meta">
              {birth ? <span className="player-hero__chip">Дата рождения: {birth}</span> : null}
              {player.is_legionnaire ? (
                <span className="player-hero__chip player-hero__chip--legionnaire">Легионер</span>
              ) : null}
              {captainOf ? (
                <Link
                  to={`/teams/${captainOf.id}`}
                  className="player-hero__chip player-hero__chip--captain"
                  title={`Капитан команды ${captainOf.name}`}
                >
                  <TeamLogo name={captainOf.name} logoUrl={logos.get(captainOf.id)} size="xs" />
                  <span className="player-hero__chip-text">Капитан команды {captainOf.name}</span>
                </Link>
              ) : null}
            </div>

            <div className="player-hero__team-row">
              {team ? (
                <Link to={`/teams/${team.id}`} className="player-hero__team" title={team.name}>
                  <TeamLogo name={team.name} logoUrl={logos.get(team.id)} size="md" />
                  <span className="player-hero__team-body">
                    <span className="player-hero__team-label">Текущая команда</span>
                    <span className="player-hero__team-name">{team.name}</span>
                  </span>
                  <ChevronRightIcon width={15} height={15} className="player-hero__team-arrow" />
                </Link>
              ) : (
                <span className="player-hero__team player-hero__team--free">
                  <span className="player-hero__free-dot" aria-hidden="true" />
                  <span className="player-hero__team-body">
                    <span className="player-hero__team-label">Текущая команда</span>
                    <span className="player-hero__team-name">Свободный агент</span>
                  </span>
                </span>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
