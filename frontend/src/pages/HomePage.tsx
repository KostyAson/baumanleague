import { useMemo, type ReactNode } from 'react';
import { useHomeQuery, useTeamsDirectory } from '../api/hooks';
import { HomeMasthead } from '../components/home/HomeMasthead';
import { MatchCard } from '../components/home/MatchCard';
import { StandingsCard } from '../components/home/StandingsCard';
import { TeamsStrip } from '../components/home/TeamsStrip';
import { BallIcon, CalendarIcon, RefreshIcon } from '../components/ui/Icons';
import { SectionHeader } from '../components/ui/SectionHeader';
import { StatePanel } from '../components/ui/StatePanel';
import { isDivisionLeague, sortHomeStandings } from '../lib/standings';
import './HomePage.css';

function HomeLoading() {
  return (
    <div className="home-skeleton" role="status" aria-live="polite" aria-busy="true">
      <span className="sr-only">Загрузка данных главной страницы…</span>

      <div className="home-standings">
        {[0, 1, 2].map((card) => (
          <div key={card} className="skeleton skeleton--table" />
        ))}
      </div>

      <div className="home-matches">
        {[0, 1].map((column) => (
          <div key={column} className="home-column">
            <div className="skeleton skeleton--heading" />
            <div className="skeleton skeleton--card" />
            <div className="skeleton skeleton--card" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function HomePage() {
  const homeQuery = useHomeQuery();
  const teamsDirectory = useTeamsDirectory();
  const home = homeQuery.data;

  const standings = useMemo(() => sortHomeStandings(home?.standings ?? []), [home?.standings]);

  const tournamentsCount = useMemo(
    () => new Set(standings.map((league) => league.tournament.id)).size,
    [standings],
  );

  const divisionsCount = useMemo(() => standings.filter(isDivisionLeague).length, [standings]);

  const heroStats = {
    teams: teamsDirectory.isReady ? teamsDirectory.teams.length : null,
    tournaments: home ? tournamentsCount : null,
    divisions: home ? divisionsCount : null,
  };

  const upcoming = home?.upcoming ?? [];
  const recent = home?.recent ?? [];
  const errorText =
    homeQuery.error instanceof Error
      ? homeQuery.error.message
      : 'Не удалось загрузить данные главной страницы.';

  let content: ReactNode;

  if (homeQuery.isPending) {
    content = <HomeLoading />;
  } else if (homeQuery.isError) {
    content = (
      <StatePanel
        tone="error"
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Ошибка загрузки"
        title="Не удалось загрузить главную страницу"
        titleAs="h2"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={() => void homeQuery.refetch()}
            disabled={homeQuery.isFetching}
          >
            <RefreshIcon width={16} height={16} />
            {homeQuery.isFetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorText}</p>
        <p>Проверьте подключение к сети и попробуйте ещё раз.</p>
      </StatePanel>
    );
  } else if (!home?.season) {
    content = (
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Скоро"
        title="Сезон ещё не открыт"
        titleAs="h2"
      >
        <p>
          Как только администратор лиги откроет новый сезон, здесь появятся турнирные таблицы,
          расписание матчей и результаты.
        </p>
      </StatePanel>
    );
  } else {
    content = (
      <>
        <section className="home-section" aria-labelledby="standings-title">
          <SectionHeader
            id="standings-title"
            title="Турнирные таблицы"
            linkTo="/tournaments"
            linkLabel="Все турниры"
          />
          {standings.length > 0 ? (
            <div className="home-standings">
              {standings.map((league) => (
                <StandingsCard
                  key={`${league.tournament.id}-${league.division?.id ?? 'none'}`}
                  league={league}
                  logos={teamsDirectory.logos}
                />
              ))}
            </div>
          ) : (
            <StatePanel
              compact
              icon={<BallIcon width={22} height={22} />}
              title="Турнирных таблиц пока нет"
              titleAs="h3"
            >
              <p>Таблицы появятся после старта турниров сезона.</p>
            </StatePanel>
          )}
        </section>

        <div className="home-matches">
          <section className="home-column" aria-labelledby="upcoming-title">
            <SectionHeader
              id="upcoming-title"
              title="Ближайшие матчи"
              linkTo="/matches"
              linkLabel="Все матчи"
            />
            {upcoming.length > 0 ? (
              <div className="home-cards">
                {upcoming.map((match) => (
                  <MatchCard
                    key={match.id}
                    match={match}
                    variant="upcoming"
                    logos={teamsDirectory.logos}
                  />
                ))}
              </div>
            ) : (
              <StatePanel
                compact
                icon={<CalendarIcon width={22} height={22} />}
                title="Ближайших матчей пока нет"
                titleAs="h3"
              >
                <p>Календарь появится, когда будут назначены даты и время игр.</p>
              </StatePanel>
            )}
          </section>

          <section className="home-column" aria-labelledby="recent-title">
            <SectionHeader
              id="recent-title"
              title="Последние результаты"
              linkTo="/matches"
              linkLabel="Все результаты"
            />
            {recent.length > 0 ? (
              <div className="home-cards">
                {recent.map((match) => (
                  <MatchCard
                    key={match.id}
                    match={match}
                    variant="recent"
                    logos={teamsDirectory.logos}
                  />
                ))}
              </div>
            ) : (
              <StatePanel
                compact
                icon={<BallIcon width={22} height={22} />}
                title="Результатов пока нет"
                titleAs="h3"
              >
                <p>Сыгранные матчи появятся здесь после закрытия протокола.</p>
              </StatePanel>
            )}
          </section>
        </div>
      </>
    );
  }

  return (
    <div className="home-page">
      <HomeMasthead
        season={home?.season ?? null}
        loading={homeQuery.isPending}
        failed={homeQuery.isError}
        stats={heroStats}
      />

      <div className="container home-page__content">{content}</div>

      <TeamsStrip teams={teamsDirectory.teams} />
    </div>
  );
}
