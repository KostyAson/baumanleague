import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { MatchDetail } from '../../api/client';
import type { PlayerPhotoMap, TeamLogoMap } from '../../api/hooks';
import { formatPlayerName } from '../../lib/format';
import { buildLineupViews, shirtNumberToShow } from '../../lib/match';
import { BallIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import '../tournaments/panels.css';
import './MatchLineupsPanel.css';

interface MatchLineupsPanelProps {
  match: MatchDetail;
  photos: PlayerPhotoMap;
  logos: TeamLogoMap;
}

/** Подсказка вместо списка игроков одной команды. */
function emptyLineupText(match: MatchDetail): string {
  if (match.status === 'cancelled') return 'Матч отменён — состав не заявлялся.';
  if (match.status === 'finished') {
    return match.technical_result
      ? 'Технический результат: состав на матч не вносится.'
      : 'Состав не внесён в протокол.';
  }
  return 'Состав ещё не заявлен — появится перед матчем.';
}

/** Подсказка, когда составов нет ни у одной из команд. */
function emptyLineupsState(match: MatchDetail): { title: string; text: string } {
  if (match.status === 'cancelled') {
    return { title: 'Матч отменён', text: 'Матч отменён, поэтому составы не заявлялись.' };
  }
  if (match.status === 'finished') {
    if (match.technical_result) {
      return {
        title: 'Технический результат',
        text: 'Матч завершён с техническим результатом — составы не вносились.',
      };
    }
    return { title: 'Составов нет', text: 'В протоколе матча нет составов команд.' };
  }
  return {
    title: 'Составов пока нет',
    text: 'Составы команд появятся после того, как их внесут в протокол матча.',
  };
}

/** Составы команд матча: вратарь отмечен, номера и ссылки на профили игроков. */
export function MatchLineupsPanel({ match, photos, logos }: MatchLineupsPanelProps) {
  const views = useMemo(() => buildLineupViews(match), [match]);
  const mvpId = match.mvp?.id ?? null;
  const state = emptyLineupsState(match);

  if (views.length === 0) {
    return (
      <section className="tournament-section" aria-labelledby="match-lineups-title">
        <SectionHeader id="match-lineups-title" title="Составы команд" />
        <StatePanel
          compact
          icon={<BallIcon width={22} height={22} />}
          title={state.title}
          titleAs="h3"
        >
          <p>{state.text}</p>
        </StatePanel>
      </section>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="match-lineups-title">
      <SectionHeader id="match-lineups-title" title="Составы команд" />
      <div className="match-lineups">
        {views.map((view) => (
          <article key={view.team.id} className="tournament-panel match-lineup">
            <header className="match-lineup__head">
              <h3 className="match-lineup__team-name">
                <Link
                  to={`/teams/${view.team.id}`}
                  className="match-lineup__team"
                  title={view.team.name}
                >
                  <TeamLogo name={view.team.name} logoUrl={logos.get(view.team.id)} size="md" />
                  <span className="match-lineup__team-text">{view.team.name}</span>
                </Link>
              </h3>
              {view.players.length > 0 ? (
                <span className="match-lineup__count">Игроков: {view.players.length}</span>
              ) : null}
            </header>

            {view.players.length === 0 ? (
              <p className="match-lineup__empty">{emptyLineupText(match)}</p>
            ) : (
              <ul className="match-lineup__list">
                {view.players.map((entry) => {
                  const player = entry.player;
                  const name = formatPlayerName(player);
                  const number = shirtNumberToShow(entry.shirt_number);
                  const isMvp = mvpId != null && player.id === mvpId;
                  const hasBadges = entry.is_goalkeeper || isMvp;

                  return (
                    <li key={player.id} className="match-lineup__item">
                      <Link
                        to={`/players/${player.id}`}
                        className="match-lineup__player"
                        title={name}
                      >
                        <span
                          className={`match-lineup__shirt${
                            number == null ? ' match-lineup__shirt--empty' : ''
                          }`}
                          title={number != null ? 'Номер на футболке' : undefined}
                        >
                          {number ?? ''}
                        </span>
                        <PlayerAvatar
                          lastName={player.last_name}
                          firstName={player.first_name}
                          photoUrl={photos.get(player.id)}
                          size="md"
                        />
                        <span className="match-lineup__player-body">
                          <span className="match-lineup__name">{name}</span>
                          {hasBadges ? (
                            <span className="match-lineup__badges">
                              {entry.is_goalkeeper ? (
                                <span className="match-lineup__badge match-lineup__badge--gk">
                                  Вратарь
                                </span>
                              ) : null}
                              {isMvp ? (
                                <span className="match-lineup__badge match-lineup__badge--mvp">
                                  MVP
                                </span>
                              ) : null}
                            </span>
                          ) : null}
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
