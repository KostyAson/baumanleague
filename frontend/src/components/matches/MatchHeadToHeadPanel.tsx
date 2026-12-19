import { useMemo, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { MatchDetail, MatchListItem, TeamRef } from '../../api/client';
import { useMatchesQuery, type TeamLogoMap } from '../../api/hooks';
import {
  formatMatchShortDate,
  formatMeetingsCount,
  getMatchDateParts,
  roundLabel,
  shortTournamentName,
  technicalResultLabel,
} from '../../lib/format';
import { getMeetingOutcome, selectHeadToHeadMatches, summarizeMeetings } from '../../lib/match';
import { tournamentTagClass } from '../../lib/profile';
import { ChevronRightIcon, HistoryIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import '../tournaments/panels.css';
import './MatchHeadToHeadPanel.css';

interface MatchHeadToHeadPanelProps {
  match: MatchDetail;
  logos: TeamLogoMap;
}

interface HeadToHeadRowProps {
  meeting: MatchListItem;
  currentMatchId: number;
  teamAId: number;
  teamBId: number;
  logos: TeamLogoMap;
}

const EMPTY_MATCHES: MatchListItem[] = [];

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

/** Строка истории встреч: дата, команды со счётом и ссылка на протокол, турнир и стадия. */
function HeadToHeadRow({ meeting, currentMatchId, teamAId, teamBId, logos }: HeadToHeadRowProps) {
  const home = meeting.home_team ?? null;
  const away = meeting.away_team ?? null;
  const date = getMatchDateParts(meeting.scheduled_at);
  const dateLabel = formatMatchShortDate(meeting.scheduled_at);
  const isCurrent = meeting.id === currentMatchId;

  const outcome = getMeetingOutcome(meeting, teamAId, teamBId);
  const winnerId = outcome === 'teamA' ? teamAId : outcome === 'teamB' ? teamBId : null;
  const loserId = outcome === 'teamA' ? teamBId : outcome === 'teamB' ? teamAId : null;

  const resultClass = (teamId: number | undefined) => {
    if (teamId == null || winnerId == null) return '';
    if (teamId === winnerId) return ' is-winner';
    if (teamId === loserId) return ' is-loser';
    return '';
  };

  const names = {
    home: home?.name ?? 'Команда не определена',
    away: away?.name ?? 'Команда не определена',
  };
  const scoreLinkLabel = `Открыть протокол матча: ${names.home} — ${names.away}`;

  const notes: string[] = [];
  if (meeting.technical_result) notes.push(technicalResultLabel(meeting.technical_result));
  if (meeting.home_penalties != null && meeting.away_penalties != null) {
    notes.push(`Пенальти: ${meeting.home_penalties}:${meeting.away_penalties}`);
  }

  const teamLink = (side: 'home' | 'away', team: TeamRef | null) => {
    const name = names[side];
    const content =
      side === 'home' ? (
        <>
          <TeamLogo name={name} logoUrl={team ? logos.get(team.id) : undefined} size="xs" />
          <span className="match-h2h__row-name">{name}</span>
        </>
      ) : (
        <>
          <span className="match-h2h__row-name">{name}</span>
          <TeamLogo name={name} logoUrl={team ? logos.get(team.id) : undefined} size="xs" />
        </>
      );
    const className = `match-h2h__row-team match-h2h__row-team--${side}${resultClass(team?.id)}`;

    return team ? (
      <Link to={`/teams/${team.id}`} className={className} title={name}>
        {content}
      </Link>
    ) : (
      <span className={className}>{content}</span>
    );
  };

  return (
    <article className={`match-h2h__row${isCurrent ? ' is-current' : ''}`}>
      <div className="match-h2h__row-when">
        {dateLabel ? (
          <time
            className="match-h2h__row-date"
            dateTime={date.dateTime ?? undefined}
            title={date.fullLabel}
          >
            {dateLabel}
          </time>
        ) : (
          <span className="match-h2h__row-date match-h2h__row-date--empty">Дата не назначена</span>
        )}
        {date.timeLabel ? <span className="match-h2h__row-time">{date.timeLabel}</span> : null}
        {isCurrent ? <span className="match-h2h__current">Этот матч</span> : null}
      </div>

      <div className="match-h2h__row-center">
        <div className="match-h2h__row-teams">
          {teamLink('home', home)}
          <Link
            to={`/matches/${meeting.id}`}
            className="match-h2h__row-score"
            aria-label={scoreLinkLabel}
            title="Открыть протокол матча"
          >
            <span className={`match-h2h__row-score-value${resultClass(home?.id)}`}>
              {meeting.home_score ?? '—'}
            </span>
            <span className="match-h2h__row-sep" aria-hidden="true">
              :
            </span>
            <span className={`match-h2h__row-score-value${resultClass(away?.id)}`}>
              {meeting.away_score ?? '—'}
            </span>
          </Link>
          {teamLink('away', away)}
        </div>
        {notes.length > 0 ? <p className="match-h2h__row-note">{notes.join(' · ')}</p> : null}
      </div>

      <div className="match-h2h__row-side">
        <Link
          to={`/tournaments/${meeting.tournament.id}`}
          className={`${tournamentTagClass(meeting.tournament.type)} match-h2h__row-tag`}
          title={meeting.tournament.name}
        >
          <span>{shortTournamentName(meeting.tournament.name)}</span>
        </Link>
        <div className="match-h2h__row-meta">
          <span className="match-h2h__row-round">
            {roundLabel(meeting.tournament.type, meeting.round)}
          </span>
          <Link
            to={`/matches/${meeting.id}`}
            className="match-h2h__row-more"
            aria-label={scoreLinkLabel}
          >
            Протокол
            <ChevronRightIcon width={12} height={12} />
          </Link>
        </div>
      </div>
    </article>
  );
}

/** Личные встречи команд: сводка побед, ничьих и поражений и история очных матчей. */
export function MatchHeadToHeadPanel({ match, logos }: MatchHeadToHeadPanelProps) {
  const teamA = match.home_team ?? null;
  const teamB = match.away_team ?? null;
  const bothTeams = teamA != null && teamB != null;

  const query = useMatchesQuery({
    team: teamA?.id ?? teamB?.id ?? null,
    status: 'finished',
    order: 'desc',
    enabled: bothTeams,
  });

  const meetings = useMemo(() => {
    if (!teamA || !teamB || !query.data) return EMPTY_MATCHES;
    return selectHeadToHeadMatches(query.data, teamA.id, teamB.id);
  }, [query.data, teamA, teamB]);

  const stats = useMemo(
    () => (teamA && teamB ? summarizeMeetings(meetings, teamA.id, teamB.id) : null),
    [meetings, teamA, teamB],
  );

  let content: ReactNode;

  if (!teamA || !teamB || !stats) {
    content = (
      <StatePanel
        compact
        icon={<HistoryIcon width={22} height={22} />}
        title="Соперник ещё не определён"
        titleAs="h3"
      >
        <p>Личные встречи появятся, когда станут известны обе команды матча.</p>
      </StatePanel>
    );
  } else if (query.isPending || query.isPlaceholderData) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка личных встреч…</span>
      </div>
    );
  } else if (query.isError) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<HistoryIcon width={22} height={22} />}
        title="Не удалось загрузить историю встреч"
        titleAs="h3"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            <RefreshIcon width={15} height={15} />
            {query.isFetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorMessage(query.error, 'Не удалось загрузить личные встречи команд.')}</p>
      </StatePanel>
    );
  } else if (meetings.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<HistoryIcon width={22} height={22} />}
        title="Команды ещё не встречались"
        titleAs="h3"
      >
        <p>
          Завершённых очных матчей у этих команд пока нет — статистика появится после первой
          встречи.
        </p>
      </StatePanel>
    );
  } else {
    const barLabel = `Победы ${teamA.name}: ${stats.winsA}, ничьи: ${stats.draws}, победы ${teamB.name}: ${stats.winsB}`;

    content = (
      <div className="tournament-panel match-h2h">
        <div className="match-h2h__summary">
          <div className="match-h2h__board">
            <Link
              to={`/teams/${teamA.id}`}
              className="match-h2h__team match-h2h__team--a"
              title={teamA.name}
            >
              <TeamLogo name={teamA.name} logoUrl={logos.get(teamA.id)} size="md" />
              <span className="match-h2h__team-name">{teamA.name}</span>
            </Link>
            <span className="match-h2h__total">{formatMeetingsCount(stats.total)}</span>
            <Link
              to={`/teams/${teamB.id}`}
              className="match-h2h__team match-h2h__team--b"
              title={teamB.name}
            >
              <span className="match-h2h__team-name">{teamB.name}</span>
              <TeamLogo name={teamB.name} logoUrl={logos.get(teamB.id)} size="md" />
            </Link>
          </div>

          <dl className="match-h2h__stats">
            <div className="match-h2h__stat match-h2h__stat--a">
              <dt>
                <span className="match-h2h__dot match-h2h__dot--a" aria-hidden="true" />
                <span className="sr-only">{teamA.name}: </span>
                Победы
              </dt>
              <dd>{stats.winsA}</dd>
            </div>
            <div className="match-h2h__stat match-h2h__stat--draw">
              <dt>
                <span className="match-h2h__dot match-h2h__dot--draw" aria-hidden="true" />
                Ничьи
              </dt>
              <dd>{stats.draws}</dd>
            </div>
            <div className="match-h2h__stat match-h2h__stat--b">
              <dt>
                <span className="match-h2h__dot match-h2h__dot--b" aria-hidden="true" />
                <span className="sr-only">{teamB.name}: </span>
                Победы
              </dt>
              <dd>{stats.winsB}</dd>
            </div>
          </dl>

          <div className="match-h2h__bar" role="img" aria-label={barLabel}>
            {stats.winsA > 0 ? (
              <span
                className="match-h2h__seg match-h2h__seg--a"
                style={{ flexGrow: stats.winsA }}
              />
            ) : null}
            {stats.draws > 0 ? (
              <span
                className="match-h2h__seg match-h2h__seg--draw"
                style={{ flexGrow: stats.draws }}
              />
            ) : null}
            {stats.winsB > 0 ? (
              <span
                className="match-h2h__seg match-h2h__seg--b"
                style={{ flexGrow: stats.winsB }}
              />
            ) : null}
          </div>

          {stats.bothLose > 0 ? (
            <p className="match-h2h__note">
              Ещё {formatMeetingsCount(stats.bothLose)} без победителя: техническое поражение обеим
              командам. В победы и ничьи такие матчи не входят.
            </p>
          ) : null}
        </div>

        <div className="match-h2h__list">
          {meetings.map((meeting) => (
            <HeadToHeadRow
              key={meeting.id}
              meeting={meeting}
              currentMatchId={match.id}
              teamAId={teamA.id}
              teamBId={teamB.id}
              logos={logos}
            />
          ))}
        </div>

        <p className="tournament-panel__hint">
          Учитываются завершённые матчи всех турниров; победитель серии пенальти считается
          победителем встречи.
        </p>
      </div>
    );
  }

  return (
    <section className="tournament-section match-h2h-section" aria-labelledby="match-h2h-title">
      <SectionHeader id="match-h2h-title" title="Личные встречи" />
      {content}
    </section>
  );
}
