import { Link } from 'react-router-dom';
import type { SeasonListItem } from '../../api/client';
import { formatSeasonRange } from '../../lib/format';
import { ArrowRightIcon } from '../ui/Icons';
import './HomeMasthead.css';

interface HomeMastheadProps {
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

/** Шапка главной: сезон, название лиги, ссылки-действия и сводка по лиге. */
export function HomeMasthead({ season, loading, failed, stats }: HomeMastheadProps) {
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
    <section className="home-masthead" aria-labelledby="home-hero-title">
      <div className="container">
        <div className="home-masthead__top">
          <div className="home-masthead__main">
            <p className="home-masthead__season">
              <span>{seasonLabel}</span>
              {seasonRange ? (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="home-masthead__season-range">{seasonRange}</span>
                </>
              ) : null}
            </p>

            <h1 id="home-hero-title" className="home-masthead__title">
              Бауманская футбольная <span className="home-masthead__title-accent">лига</span>
            </h1>

            <p className="home-masthead__lead">
              Турнирные таблицы, календарь матчей и статистика игроков — всё о футболе МГТУ
              им.&nbsp;Н.&nbsp;Э.&nbsp;Баумана в одном месте.
            </p>

            <div className="home-masthead__actions">
              <Link to="/tournaments" className="button button--primary">
                Турниры
                <ArrowRightIcon width={15} height={15} />
              </Link>
              <Link to="/statistics" className="button button--outline">
                Статистика
              </Link>
            </div>
          </div>

          <img
            className="home-masthead__crest"
            src="/logo.png"
            alt="Герб Бауманской футбольной лиги"
            width={352}
            height={294}
            fetchPriority="high"
          />
        </div>

        <dl className="home-masthead__stats">
          {statItems.map((item) => (
            <div key={item.label} className="home-masthead__stat">
              <dd className="num">
                {item.value === null ? '—' : numberFormatter.format(item.value)}
              </dd>
              <dt>{item.label}</dt>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
