import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { MatchDetail } from '../../api/client';
import type { PlayerPhotoMap, TeamLogoMap } from '../../api/hooks';
import { formatPlayerName } from '../../lib/format';
import { findLineupEntry, shirtNumberToShow } from '../../lib/match';
import { ChevronRightIcon, StarIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { SectionHeader } from '../ui/SectionHeader';
import { TeamLogo } from '../ui/TeamLogo';
import '../tournaments/panels.css';
import './MatchMvpPanel.css';

interface MatchMvpPanelProps {
  match: MatchDetail;
  photos: PlayerPhotoMap;
  logos: TeamLogoMap;
}

function emptyMvpText(match: MatchDetail): string {
  if (match.status === 'cancelled') return 'Матч отменён — MVP не выбирается.';
  if (match.status === 'finished') return 'MVP в протоколе матча не указан.';
  return 'MVP появится после закрытия протокола матча.';
}

/** Лучший игрок матча: фото, ФИО со ссылкой на профиль и команда из состава. */
export function MatchMvpPanel({ match, photos, logos }: MatchMvpPanelProps) {
  const mvp = match.mvp ?? null;
  const lookup = useMemo(() => findLineupEntry(match.lineups, mvp), [match.lineups, mvp]);

  if (!mvp) {
    return (
      <section className="tournament-section" aria-labelledby="match-mvp-title">
        <SectionHeader id="match-mvp-title" title="MVP матча" />
        <div className="tournament-panel match-mvp match-mvp--empty">
          <p className="match-mvp__empty">{emptyMvpText(match)}</p>
        </div>
      </section>
    );
  }

  const name = formatPlayerName(mvp);
  const team = lookup?.team ?? null;
  const number = shirtNumberToShow(lookup?.entry.shirt_number);

  return (
    <section className="tournament-section" aria-labelledby="match-mvp-title">
      <SectionHeader id="match-mvp-title" title="MVP матча" />
      <div className="tournament-panel match-mvp">
        <Link to={`/players/${mvp.id}`} className="match-mvp__player" title={name}>
          <span className="match-mvp__avatar-wrap">
            <PlayerAvatar
              lastName={mvp.last_name}
              firstName={mvp.first_name}
              photoUrl={photos.get(mvp.id)}
              size="lg"
              className="match-mvp__avatar"
            />
          </span>
          <span className="match-mvp__body">
            <span className="match-mvp__kicker">
              <StarIcon width={13} height={13} />
              Лучший игрок матча
            </span>
            <span className="match-mvp__name">{name}</span>
            {number != null ? (
              <span className="match-mvp__number" title="Номер на футболке">
                #{number}
              </span>
            ) : null}
          </span>
          <ChevronRightIcon width={16} height={16} className="match-mvp__arrow" />
        </Link>

        {team ? (
          <Link to={`/teams/${team.id}`} className="match-mvp__team" title={team.name}>
            <TeamLogo name={team.name} logoUrl={logos.get(team.id)} size="xs" />
            <span className="match-mvp__team-name">{team.name}</span>
          </Link>
        ) : null}
      </div>
    </section>
  );
}
