import { Link } from 'react-router-dom';
import { LEAGUE_CONTACTS } from '../../config/contacts';
import { MAIN_NAV } from '../../config/navigation';
import { TelegramIcon, VkIcon } from '../ui/Icons';
import { Brand } from './Brand';
import './Footer.css';

export function Footer() {
  const year = new Date().getFullYear();

  return (
    <footer className="site-footer">
      <div className="container">
        <div className="site-footer__inner">
          <div className="site-footer__brand">
            <Brand />
            <p className="site-footer__tagline">
              Студенческая футбольная лига МГТУ им. Н. Э. Баумана: турнирные таблицы, результаты
              матчей и статистика игроков.
            </p>
          </div>

          <div>
            <h2 className="site-footer__title">Разделы</h2>
            <nav aria-label="Навигация в подвале">
              <ul className="site-footer__nav">
                {MAIN_NAV.map((item) => (
                  <li key={item.to}>
                    <Link to={item.to} className="site-footer__link">
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          </div>

          <div>
            <h2 className="site-footer__title">Контакты</h2>
            <ul className="site-footer__contacts">
              <li>
                <a
                  href={LEAGUE_CONTACTS.telegram}
                  target="_blank"
                  rel="noreferrer"
                  className="site-footer__contact"
                >
                  <TelegramIcon width={17} height={17} />
                  <span>Telegram</span>
                </a>
              </li>
              <li>
                <a
                  href={LEAGUE_CONTACTS.vk}
                  target="_blank"
                  rel="noreferrer"
                  className="site-footer__contact"
                >
                  <VkIcon width={18} height={18} />
                  <span>ВКонтакте</span>
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="site-footer__bottom">
          <span>© {year} Bauman League</span>
          <span>Бауманская футбольная лига</span>
        </div>
      </div>
    </footer>
  );
}
