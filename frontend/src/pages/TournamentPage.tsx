import { Link, useParams } from 'react-router-dom';
import {
  useTeamsDirectory,
  useTournamentBracketQuery,
  useTournamentDetailQuery,
  useTournamentMatchesQuery,
  useTournamentStandingsQuery,
} from '../api/hooks';
import { CupBracket } from '../components/tournaments/CupBracket';
import { LeadersCard } from '../components/tournaments/LeadersCard';
import { StandingsTable } from '../components/tournaments/StandingsTable';
import { SupercupMatchPanel } from '../components/tournaments/SupercupMatchPanel';
import { TournamentHero } from '../components/tournaments/TournamentHero';
import { TournamentMatchesCard } from '../components/tournaments/TournamentMatchesCard';
import { TournamentTeams } from '../components/tournaments/TournamentTeams';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import '../components/tournaments/panels.css';
import './TournamentPage.css';

function parseTournamentId(value: string | undefined): number | null {
  if (!value) return null;
  const id = Number(value);
  return Number.isInteger(id) && id > 0 ? id : null;
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function TournamentLoading() {
  return (
    <div className="tournament-page">
      <div
        className="container tournament-page__skeleton"
        role="status"
        aria-busy="true"
        aria-live="polite"
      >
        <span className="sr-only">Загрузка турнира…</span>
        <div className="tournament-skeleton tournament-skeleton--hero" />
        <div className="tournament-layout">
          <div className="tournament-skeleton tournament-skeleton--panel" />
          <div className="tournament-skeleton tournament-skeleton--panel" />
        </div>
      </div>
    </div>
  );
}

function InvalidTournament() {
  return (
    <div className="container page tournament-page__not-found">
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Турнир не найден"
        title="Такого турнира нет"
        titleAs="h1"
        actions={
          <Link to="/tournaments" className="button button--dark">
            Ко всем турнирам
          </Link>
        }
      >
        <p>Проверьте ссылку или выберите турнир в списке соревнований сезона.</p>
      </StatePanel>
    </div>
  );
}

export function TournamentPage() {
  const { id: idParam } = useParams();
  const tournamentId = parseTournamentId(idParam);
  const teamsDirectory = useTeamsDirectory();
  const detailQuery = useTournamentDetailQuery(tournamentId);
  const tournament = detailQuery.data;
  const isLeague = tournament?.type === 'league';
  const isCup = tournament?.type === 'cup';
  const isSupercup = tournament?.type === 'supercup';

  const standingsQuery = useTournamentStandingsQuery(tournamentId, isLeague);
  const bracketQuery = useTournamentBracketQuery(tournamentId, isCup);
  const matchesQuery = useTournamentMatchesQuery(tournamentId);

  if (tournamentId == null) return <InvalidTournament />;
  if (detailQuery.isPending) return <TournamentLoading />;

  if (detailQuery.isError || !tournament) {
    return (
      <div className="container page tournament-page__error">
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось открыть турнир"
          titleAs="h1"
          actions={
            <>
              <button
                type="button"
                className="button button--dark"
                onClick={() => void detailQuery.refetch()}
                disabled={detailQuery.isFetching}
              >
                <RefreshIcon width={16} height={16} />
                {detailQuery.isFetching ? 'Загружаем…' : 'Повторить'}
              </button>
              <Link to="/tournaments" className="button button--outline">
                Ко всем турнирам
              </Link>
            </>
          }
        >
          <p>{errorMessage(detailQuery.error, 'Не удалось загрузить данные турнира.')}</p>
        </StatePanel>
      </div>
    );
  }

  const standingsErrorText = standingsQuery.isError
    ? errorMessage(standingsQuery.error, 'Не удалось загрузить турнирную таблицу.')
    : null;
  const bracketErrorText = bracketQuery.isError
    ? errorMessage(bracketQuery.error, 'Не удалось загрузить сетку кубка.')
    : null;
  const matchesErrorText = matchesQuery.isError
    ? errorMessage(matchesQuery.error, 'Не удалось загрузить матчи турнира.')
    : null;

  return (
    <div className="tournament-page">
      <TournamentHero tournament={tournament} logos={teamsDirectory.logos} />

      <div className="container tournament-page__content">
        <div className="tournament-layout">
          <div className="tournament-layout__primary">
            {isLeague ? (
              <StandingsTable
                rows={standingsQuery.data}
                loading={standingsQuery.isPending}
                errorText={standingsErrorText}
                onRetry={() => void standingsQuery.refetch()}
                fetching={standingsQuery.isFetching}
                logos={teamsDirectory.logos}
              />
            ) : null}

            {isCup ? (
              <CupBracket
                bracket={bracketQuery.data}
                loading={bracketQuery.isPending}
                errorText={bracketErrorText}
                onRetry={() => void bracketQuery.refetch()}
                fetching={bracketQuery.isFetching}
                logos={teamsDirectory.logos}
              />
            ) : null}

            {isSupercup ? (
              <SupercupMatchPanel
                matches={matchesQuery.data}
                loading={matchesQuery.isPending}
                errorText={matchesErrorText}
                onRetry={() => void matchesQuery.refetch()}
                fetching={matchesQuery.isFetching}
                logos={teamsDirectory.logos}
              />
            ) : null}

            {!isLeague && !isCup && !isSupercup ? (
              <StatePanel
                compact
                icon={<BallIcon width={22} height={22} />}
                title="Турнир без таблицы и сетки"
                titleAs="h3"
              >
                <p>Для этого типа турнира основная информация пока недоступна.</p>
              </StatePanel>
            ) : null}
          </div>

          <aside className="tournament-layout__stats" aria-label="Статистика турнира">
            <LeadersCard tournamentId={tournament.id} logos={teamsDirectory.logos} />
          </aside>

          {!isSupercup ? (
            <div className="tournament-layout__matches">
              <TournamentMatchesCard
                tournamentId={tournament.id}
                matches={matchesQuery.data}
                loading={matchesQuery.isPending}
                errorText={matchesErrorText}
                onRetry={() => void matchesQuery.refetch()}
                fetching={matchesQuery.isFetching}
                logos={teamsDirectory.logos}
              />
            </div>
          ) : null}
        </div>

        <TournamentTeams teams={tournament.teams} logos={teamsDirectory.logos} />
      </div>
    </div>
  );
}
