import { Link } from 'react-router-dom';
import type { MatchDetail } from '../../api/client';
import {
  capitalize,
  getMatchDateParts,
  roundLabel,
  shortTournamentName,
  technicalResultLabel,
} from '../../lib/format';
import { hasPenalties, matchStatusLabel, protocolStatusLabel } from '../../lib/match';
import { tournamentTagClass } from '../../lib/profile';
import { MapPinIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import '../tournaments/panels.css';
import './MatchInfoPanel.css';

interface MatchInfoPanelProps {
  match: MatchDetail;
}

/** Судьи матча: назначенные аккаунты, либо архивное ФИО, если аккаунтов нет. */
function refereeNames(match: MatchDetail): string[] {
  const names = match.referees
    .map((referee) => (referee.full_name ?? '').trim())
    .filter((name) => name.length > 0);
  const archived = match.referee_name?.trim();
  if (names.length === 0 && archived) names.push(archived);
  return names;
}

/** Справка о матче: турнир, стадия, дата, площадка, судья, статус и протокол. */
export function MatchInfoPanel({ match }: MatchInfoPanelProps) {
  const date = getMatchDateParts(match.scheduled_at);
  const { tournament } = match;
  const referees = refereeNames(match);
  const penalties = hasPenalties(match);

  return (
    <section className="tournament-section" aria-labelledby="match-info-title">
      <SectionHeader id="match-info-title" title="О матче" />
      <div className="tournament-panel match-info">
        <dl className="match-info__list">
          <div className="match-info__row">
            <dt>Турнир</dt>
            <dd>
              <Link
                to={`/tournaments/${tournament.id}`}
                className={`${tournamentTagClass(tournament.type)} match-info__tag`}
                title={tournament.name}
              >
                <span>{shortTournamentName(tournament.name)}</span>
              </Link>
            </dd>
          </div>

          <div className="match-info__row">
            <dt>Стадия</dt>
            <dd>{roundLabel(tournament.type, match.round)}</dd>
          </div>

          <div className="match-info__row">
            <dt>Дата и время</dt>
            <dd>
              {date.dateTime ? (
                <time dateTime={date.dateTime}>{capitalize(date.fullLabel)}</time>
              ) : (
                <span className="match-info__muted">Не назначена</span>
              )}
            </dd>
          </div>

          <div className="match-info__row">
            <dt>Площадка</dt>
            <dd>
              {match.venue ? (
                <span className="match-info__venue">
                  <MapPinIcon width={14} height={14} />
                  <span className="match-info__venue-body">
                    <span>{match.venue.name}</span>
                    {match.venue.address ? (
                      <span className="match-info__venue-address">{match.venue.address}</span>
                    ) : null}
                  </span>
                </span>
              ) : (
                <span className="match-info__muted">Не указана</span>
              )}
            </dd>
          </div>

          <div className="match-info__row">
            <dt>{referees.length > 1 ? 'Судьи' : 'Судья'}</dt>
            <dd>
              {referees.length > 0 ? (
                referees.join(', ')
              ) : (
                <span className="match-info__muted">Не указан</span>
              )}
            </dd>
          </div>

          <div className="match-info__row">
            <dt>Статус матча</dt>
            <dd>
              <span className={`match-info__chip match-info__chip--${match.status}`}>
                {matchStatusLabel(match.status)}
              </span>
            </dd>
          </div>

          <div className="match-info__row">
            <dt>Протокол</dt>
            <dd>
              <span className={`match-info__chip match-info__chip--${match.protocol_status}`}>
                {protocolStatusLabel(match.protocol_status)}
              </span>
            </dd>
          </div>

          {penalties ? (
            <div className="match-info__row">
              <dt>Серия пенальти</dt>
              <dd>
                {match.home_penalties} : {match.away_penalties}
              </dd>
            </div>
          ) : null}

          {match.technical_result ? (
            <div className="match-info__row">
              <dt>Технический результат</dt>
              <dd>{technicalResultLabel(match.technical_result)}</dd>
            </div>
          ) : null}
        </dl>
      </div>
    </section>
  );
}
