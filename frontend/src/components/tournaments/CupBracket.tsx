import { Link } from 'react-router-dom';
import type { BracketMatch, TournamentBracket } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { getMatchStatusBadge } from '../../lib/format';
import { cupRoundName, getBracketMatchWinner } from '../../lib/tournaments';
import { BallIcon, ChevronRightIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import './panels.css';
import './CupBracket.css';

interface CupBracketProps {
  bracket: TournamentBracket | undefined;
  loading: boolean;
  errorText: string | null;
  onRetry: () => void;
  fetching: boolean;
  logos: TeamLogoMap;
}

interface BracketMatchCardProps {
  match: BracketMatch;
  logos: TeamLogoMap;
}

function BracketMatchCard({ match, logos }: BracketMatchCardProps) {
  const winner = getBracketMatchWinner(match);
  const isBye =
    match.status === 'cancelled' &&
    Boolean(match.home_team || match.away_team) &&
    !(match.home_team && match.away_team);
  const badge = isBye ? null : getMatchStatusBadge(match);
  const penaltiesPlayed =
    match.status === 'finished' && match.home_penalties != null && match.away_penalties != null;
  const showScore =
    match.status === 'finished' || match.home_score != null || match.away_score != null;

  const rows = [
    { side: 'home' as const, team: match.home_team, score: match.home_score },
    { side: 'away' as const, team: match.away_team, score: match.away_score },
  ].filter((row) => !isBye || row.team);

  return (
    <div className="bracket-match">
      {rows.map((row) => {
        const rowClasses = ['bracket-match__row'];
        if (winner === row.side) rowClasses.push('is-winner');
        else if (winner && winner !== row.side) rowClasses.push('is-loser');

        const team = row.team;

        return (
          <div key={row.side} className={rowClasses.join(' ')}>
            {team ? (
              <Link to={`/teams/${team.id}`} className="bracket-match__team-link" title={team.name}>
                <TeamLogo name={team.name} logoUrl={logos.get(team.id)} size="xs" />
                <span className="bracket-match__name">{team.name}</span>
              </Link>
            ) : (
              <span className="bracket-match__placeholder">Соперник определяется</span>
            )}
            {showScore && team ? (
              <span className="bracket-match__score">{row.score ?? '—'}</span>
            ) : null}
          </div>
        );
      })}

      {penaltiesPlayed ? (
        <p className="bracket-match__note">
          Пенальти: {match.home_penalties}:{match.away_penalties}
        </p>
      ) : null}

      <div className="bracket-match__foot">
        {badge ? (
          <span className={`bracket-match__status bracket-match__status--${badge.tone}`}>
            {badge.label}
          </span>
        ) : (
          <span />
        )}
        {isBye ? (
          <span className="bracket-match__bye">Проход без игры</span>
        ) : (
          <Link to={`/matches/${match.id}`} className="bracket-match__link">
            Протокол
            <ChevronRightIcon width={12} height={12} />
          </Link>
        )}
      </div>
    </div>
  );
}

export function CupBracket({
  bracket,
  loading,
  errorText,
  onRetry,
  fetching,
  logos,
}: CupBracketProps) {
  const rounds = bracket?.rounds ?? [];
  const totalRounds = rounds.length;

  let content;

  if (loading) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка сетки кубка…</span>
      </div>
    );
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<BallIcon width={22} height={22} />}
        title="Не удалось загрузить сетку"
        titleAs="h3"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={onRetry}
            disabled={fetching}
          >
            <RefreshIcon width={15} height={15} />
            {fetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorText}</p>
      </StatePanel>
    );
  } else if (rounds.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<BallIcon width={22} height={22} />}
        title="Сетка кубка ещё не сформирована"
        titleAs="h3"
      >
        <p>Сетка появится после жеребьёвки и генерации в панели администратора лиги.</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="tournament-panel cup-bracket-panel">
        <div className="cup-bracket__scroller">
          <div className="cup-bracket__rounds">
            {rounds.map((round, roundIndex) => {
              const title = cupRoundName(roundIndex, totalRounds);
              return (
                <section key={round.round} className="cup-bracket__round" aria-label={title}>
                  <h3 className="cup-bracket__round-title">{title}</h3>
                  <div className="cup-bracket__matches">
                    {round.matches.map((match) => (
                      <BracketMatchCard key={match.id} match={match} logos={logos} />
                    ))}
                  </div>
                </section>
              );
            })}
          </div>
        </div>
        <p className="tournament-panel__hint">
          Олимпийская система: один матч в паре, при ничьей сразу серия пенальти.
        </p>
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="tournament-bracket-title">
      <SectionHeader id="tournament-bracket-title" title="Сетка кубка" />
      {content}
    </section>
  );
}
