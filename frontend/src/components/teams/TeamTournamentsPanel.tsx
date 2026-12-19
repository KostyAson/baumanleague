import { useMemo, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { TeamPlayerStat } from '../../api/client';
import {
  usePlayerPhotos,
  useTeamSeasonTournaments,
  type PlayerPhotoMap,
  type TeamSeasonTournamentEntry,
} from '../../api/hooks';
import {
  formatGamesCount,
  formatGoalDifference,
  formatPlayerName,
  shortTournamentName,
} from '../../lib/format';
import { formatPlace, formatPoints, tournamentTagClass } from '../../lib/profile';
import {
  getTournamentHeading,
  tournamentFormatLabel,
  tournamentStatusLabel,
  tournamentTypeLabel,
} from '../../lib/tournaments';
import { BallIcon, RefreshIcon, TrophyIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import '../tournaments/panels.css';
import './TeamTournamentsPanel.css';

interface TeamTournamentsPanelProps {
  teamId: number;
  seasonId: number | null;
  seasonName?: string | null;
}

function formLetter(form: string): string {
  if (form === 'W') return 'В';
  if (form === 'D') return 'Н';
  return 'П';
}

function formWord(form: string): string {
  if (form === 'W') return 'Победа';
  if (form === 'D') return 'Ничья';
  return 'Поражение';
}

interface LeaderGroupProps {
  title: string;
  entries: TeamPlayerStat[];
  photos: PlayerPhotoMap;
}

function LeaderGroup({ title, entries, photos }: LeaderGroupProps) {
  if (entries.length === 0) return null;

  return (
    <div className="team-tournament-card__leader-group">
      <h4 className="team-tournament-card__leader-title">{title}</h4>
      <ul className="team-tournament-card__leader-list">
        {entries.map((entry) => {
          const name = formatPlayerName(entry.player);
          return (
            <li key={entry.player.id} className="team-tournament-card__leader">
              <Link
                to={`/players/${entry.player.id}`}
                className="team-tournament-card__player"
                title={name}
              >
                <PlayerAvatar
                  lastName={entry.player.last_name}
                  firstName={entry.player.first_name}
                  photoUrl={photos.get(entry.player.id)}
                  size="xs"
                />
                <span className="team-tournament-card__player-name">{name}</span>
              </Link>
              <span className="team-tournament-card__value" title={formatGamesCount(entry.games)}>
                {entry.value}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

interface TournamentCardProps {
  entry: TeamSeasonTournamentEntry;
  teamId: number;
  photos: PlayerPhotoMap;
}

function TournamentCard({ entry, teamId, photos }: TournamentCardProps) {
  const { tournament, stats } = entry;
  const heading = getTournamentHeading(tournament);
  const standing = stats?.standing ?? null;
  const scorers = stats?.top_scorers ?? [];
  const assists = stats?.top_assists ?? [];
  const isWinner = tournament.winner?.id === teamId;
  const hasLeaders = scorers.length > 0 || assists.length > 0;

  return (
    <article className="team-tournament-card">
      <div className="team-tournament-card__head">
        <Link
          to={`/tournaments/${tournament.id}`}
          className="team-tournament-card__title"
          title={tournament.name}
        >
          <span
            className={`team-tournament-card__code team-tournament-card__code--${heading.tone}`}
          >
            {heading.code}
          </span>
          <span className="team-tournament-card__name">{heading.title}</span>
        </Link>
        <span className={`${tournamentTagClass(tournament.type)} team-tournament-card__tag`}>
          {tournamentTypeLabel(tournament.type)}
        </span>
      </div>

      <p className="team-tournament-card__meta">
        {tournamentStatusLabel(tournament.status)} · {tournamentFormatLabel(tournament)}
      </p>

      {isWinner ? (
        <p className="team-tournament-card__winner">
          <TrophyIcon width={14} height={14} />
          Победитель турнира
        </p>
      ) : null}

      {standing ? (
        <div className="team-tournament-card__standing">
          <span
            className={`team-tournament-card__place${
              standing.position <= 3 ? ` is-place-${standing.position}` : ''
            }`}
            aria-label={formatPlace(standing.position)}
          >
            {standing.position}
          </span>
          <div className="team-tournament-card__standing-body">
            <span className="team-tournament-card__standing-title">
              {formatPoints(standing.points)}
            </span>
            <span className="team-tournament-card__record">
              И {standing.played} · В {standing.won} · Н {standing.drawn} · П {standing.lost} · мячи{' '}
              {standing.goals_for}:{standing.goals_against} (
              {formatGoalDifference(standing.goal_difference)})
            </span>
          </div>
          {standing.form.length > 0 ? (
            <span
              className="team-tournament-card__form"
              role="img"
              aria-label={`Форма: ${standing.form.map(formWord).join(', ')}`}
            >
              {standing.form.map((form, index) => (
                <span
                  key={`${form}-${index}`}
                  className={`team-tournament-card__form-dot team-tournament-card__form-dot--${form.toLowerCase()}`}
                  title={formWord(form)}
                  aria-hidden="true"
                >
                  {formLetter(form)}
                </span>
              ))}
            </span>
          ) : null}
        </div>
      ) : null}

      {hasLeaders ? (
        <div className="team-tournament-card__leaders">
          <LeaderGroup title="Бомбардиры" entries={scorers} photos={photos} />
          <LeaderGroup title="Ассистенты" entries={assists} photos={photos} />
        </div>
      ) : null}

      {!standing && !isWinner && !hasLeaders ? (
        <p className="team-tournament-card__note">
          Команда участвовала в турнире «{shortTournamentName(tournament.name)}», статистика пока не
          накоплена.
        </p>
      ) : null}
    </article>
  );
}

/**
 * Турниры выбранного сезона, в которых участвует команда: строка таблицы, форма и лучшие
 * бомбардиры и ассистенты команды в каждом турнире.
 */
export function TeamTournamentsPanel({ teamId, seasonId, seasonName }: TeamTournamentsPanelProps) {
  const { items, isLoading, isFetching, isError, refetch } = useTeamSeasonTournaments(
    teamId,
    seasonId,
  );

  const playerIds = useMemo(
    () =>
      items.flatMap(({ stats }) => [
        ...(stats?.top_scorers ?? []).map((entry) => entry.player.id),
        ...(stats?.top_assists ?? []).map((entry) => entry.player.id),
      ]),
    [items],
  );
  const photos = usePlayerPhotos(playerIds);

  let content: ReactNode;

  if (isLoading) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка турниров команды…</span>
      </div>
    );
  } else if (isError) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<BallIcon width={22} height={22} />}
        title="Не удалось загрузить турниры"
        titleAs="h3"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={refetch}
            disabled={isFetching}
          >
            <RefreshIcon width={15} height={15} />
            {isFetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>Не удалось загрузить турниры команды в выбранном сезоне.</p>
      </StatePanel>
    );
  } else if (items.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<BallIcon width={22} height={22} />}
        title="Команда не участвует в турнирах сезона"
        titleAs="h3"
      >
        <p>В выбранном сезоне команда не заявлена ни в один турнир.</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="team-tournament-list">
        {items.map((entry) => (
          <TournamentCard key={entry.tournament.id} entry={entry} teamId={teamId} photos={photos} />
        ))}
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="team-tournaments-title">
      <SectionHeader
        id="team-tournaments-title"
        title={seasonName ? `Турниры · ${seasonName}` : 'Турниры сезона'}
      />
      {content}
    </section>
  );
}
