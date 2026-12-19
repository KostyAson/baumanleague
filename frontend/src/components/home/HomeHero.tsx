import { Link } from 'react-router-dom';
import type { SeasonListItem } from '../../api/client';
import { formatSeasonRange } from '../../lib/format';
import { ArrowRightIcon } from '../ui/Icons';
import './HomeHero.css';

interface HomeHeroProps {
  season: SeasonListItem | null;
  loading: boolean;
  failed: boolean;
  stats: {
    teams: number | null;
    tournaments: number | null;
    divisions: number | null;
  };
}

const numberFormatter = new Intl.NumberFormat('ru-RU');

export function HomeHero({ season, loading, failed, stats }: HomeHeroProps) {
  const seasonLabel = season
    ? season.name
    : loading
      ? 'Загрузка сезона…'
      : failed
        ? 'Данные сезона недоступны'
        : 'Сезон не выбран';
  const seasonRange = season ? formatSeasonRange(season.start_date, season.end_date) : '';
  const statItems = [
    { label: 'Команд', value: stats.teams },
    { label: 'Турниров', value: stats.tournaments },
    { label: 'Дивизионов', value: stats.divisions },
  ];

  return (
    <section className="home-hero" aria-labelledby="home-hero-title">
      <div className="container">
        <div className="home-hero__panel">
          <div className="home-hero__content">
            <p className="home-hero__season">
              <span className="home-hero__season-dot" aria-hidden="true" />
              <span>{seasonLabel}</span>
              {seasonRange ? (
                <>
                  <span className="home-hero__season-sep" aria-hidden="true">
                    ·
                  </span>
                  <span className="home-hero__season-range">{seasonRange}</span>
                </>
              ) : null}
            </p>

            <h1 id="home-hero-title" className="home-hero__title">
              Бауманская футбольная <span className="home-hero__title-accent">лига</span>
            </h1>

            <p className="home-hero__lead">
              Турнирные таблицы, календарь матчей и статистика игроков — всё о футболе МГТУ
              им.&nbsp;Н.&nbsp;Э.&nbsp;Баумана в одном месте.
            </p>

            <div className="home-hero__actions">
              <Link to="/tournaments" className="button button--primary">
                Турниры
                <ArrowRightIcon width={16} height={16} />
              </Link>
              <Link to="/statistics" className="button button--outline">
                Статистика
              </Link>
            </div>

            <dl className="home-hero__stats">
              {statItems.map((item) => (
                <div key={item.label} className="home-hero__stat">
                  <dt>{item.label}</dt>
                  <dd>{item.value === null ? '—' : numberFormatter.format(item.value)}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="home-hero__art" aria-hidden="true">
            <span className="home-hero__ring home-hero__ring--one" />
            <span className="home-hero__ring home-hero__ring--two" />
            <div className="home-hero__crest">
              <img src="/logo.png" alt="" width={352} height={294} fetchPriority="high" />
            </div>
            <span className="home-hero__chip home-hero__chip--top">МГТУ им. Н. Э. Баумана</span>
            <span className="home-hero__chip home-hero__chip--bottom">
              {season ? `Сезон ${season.name}` : 'Бауманская лига'}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
