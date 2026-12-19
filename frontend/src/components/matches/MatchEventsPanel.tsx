import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { MatchDetail, MatchEventType } from '../../api/client';
import type { PlayerPhotoMap, TeamLogoMap } from '../../api/hooks';
import { formatPlayerName } from '../../lib/format';
import {
  buildMatchEvents,
  eventTypeLabel,
  formatEventMinute,
  type MatchEventItem,
} from '../../lib/match';
import { BallIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import '../tournaments/panels.css';
import './MatchEventsPanel.css';

interface MatchEventsPanelProps {
  match: MatchDetail;
  photos: PlayerPhotoMap;
  logos: TeamLogoMap;
}

interface EventRowProps {
  item: MatchEventItem;
  photos: PlayerPhotoMap;
  logos: TeamLogoMap;
}

/** Метка события: мяч для голов, карточки для предупреждений и удалений. */
function EventMark({ type }: { type: MatchEventType }) {
  if (type === 'yellow' || type === 'red' || type === 'second_yellow') {
    return (
      <span className="match-event__cards" aria-hidden="true">
        {type !== 'red' ? (
          <span className="match-event__card-shape match-event__card-shape--yellow" />
        ) : null}
        {type !== 'yellow' ? (
          <span className="match-event__card-shape match-event__card-shape--red" />
        ) : null}
      </span>
    );
  }

  return (
    <span className="match-event__ball" aria-hidden="true">
      <BallIcon width={15} height={15} />
    </span>
  );
}

interface EmptyState {
  title: string;
  text: string;
}

/** Подсказка вместо таймлайна: зависит от статуса матча и технического результата. */
function emptyState(match: MatchDetail): EmptyState {
  if (match.status === 'cancelled') {
    return { title: 'Матч отменён', text: 'Матч отменён, поэтому события не фиксировались.' };
  }
  if (match.status === 'finished') {
    if (match.technical_result) {
      return {
        title: 'Технический результат',
        text: 'Матч завершён с техническим результатом — голы и карточки не фиксируются.',
      };
    }
    return { title: 'Событий нет', text: 'В протоколе матча нет голов и карточек.' };
  }
  return {
    title: 'Событий пока нет',
    text: 'Матч ещё не сыгран — голы и карточки появятся после внесения протокола.',
  };
}

/** Строка таймлайна: событие одной команды со стороны хозяев или гостей. */
function EventRow({ item, photos, logos }: EventRowProps) {
  const { event, side, tone } = item;
  const playerName = formatPlayerName(event.player);
  const assistName = event.assist ? formatPlayerName(event.assist) : null;
  const minuteTitle = event.minute != null ? `Минута матча: ${event.minute}` : 'Минута не указана';

  return (
    <li className={`match-event match-event--${side}`}>
      <span className="match-event__marker" title={minuteTitle}>
        {formatEventMinute(event.minute)}
      </span>

      <div className={`match-event__card match-event__card--${tone}`}>
        <div className="match-event__head">
          <span className="match-event__kind">
            <span className="match-event__mark" aria-hidden="true">
              <EventMark type={event.type} />
            </span>
            <span className="match-event__type">{eventTypeLabel(event.type)}</span>
          </span>

          <Link
            to={`/teams/${event.team.id}`}
            className="match-event__team"
            title={event.team.name}
          >
            <TeamLogo name={event.team.name} logoUrl={logos.get(event.team.id)} size="xs" />
            <span className="match-event__team-name">{event.team.short_name}</span>
          </Link>
        </div>

        <Link to={`/players/${event.player.id}`} className="match-event__player" title={playerName}>
          <PlayerAvatar
            lastName={event.player.last_name}
            firstName={event.player.first_name}
            photoUrl={photos.get(event.player.id)}
            size="sm"
          />
          <span className="match-event__name">{playerName}</span>
        </Link>

        {event.assist && assistName ? (
          <p className="match-event__assist">
            <span className="match-event__assist-label">Ассист:</span>
            <Link
              to={`/players/${event.assist.id}`}
              className="match-event__assist-link"
              title={assistName}
            >
              <PlayerAvatar
                lastName={event.assist.last_name}
                firstName={event.assist.first_name}
                photoUrl={photos.get(event.assist.id)}
                size="xs"
              />
              <span className="match-event__assist-name">{assistName}</span>
            </Link>
          </p>
        ) : null}
      </div>
    </li>
  );
}

/** Ход матча: голы с ассистентами, карточки и минуты событий на двустороннем таймлайне. */
export function MatchEventsPanel({ match, photos, logos }: MatchEventsPanelProps) {
  const items = useMemo(() => buildMatchEvents(match), [match]);
  const state = emptyState(match);

  let content;

  if (items.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<BallIcon width={22} height={22} />}
        title={state.title}
        titleAs="h3"
      >
        <p>{state.text}</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="tournament-panel match-events">
        <ol className="match-timeline">
          {items.map((item) => (
            <EventRow key={item.key} item={item} photos={photos} logos={logos} />
          ))}
        </ol>
        <p className="tournament-panel__hint">
          События расположены по минутам матча. Автогол засчитывается сопернику.
        </p>
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="match-events-title">
      <SectionHeader id="match-events-title" title="Ход матча" />
      {content}
    </section>
  );
}
