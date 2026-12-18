import { useEffect, useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { LEAGUE_CONTACTS } from '../../config/contacts';
import { MAIN_NAV } from '../../config/navigation';
import { CloseIcon, MenuIcon, TelegramIcon, VkIcon } from '../ui/Icons';
import { Brand } from './Brand';
import './Header.css';

export function Header() {
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false);
    };

    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [menuOpen]);

  const closeMenu = () => setMenuOpen(false);

  return (
    <header className="site-header">
      <div className="container site-header__inner">
        <Brand onClick={closeMenu} />

        <nav className="site-nav" aria-label="Основная навигация">
          {MAIN_NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `site-nav__link${isActive ? ' is-active' : ''}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="site-header__actions">
          <div className="header-socials">
            <a
              className="icon-button"
              href={LEAGUE_CONTACTS.telegram}
              target="_blank"
              rel="noreferrer"
              aria-label="Bauman League в Telegram"
              title="Telegram"
            >
              <TelegramIcon width={17} height={17} />
            </a>
            <a
              className="icon-button"
              href={LEAGUE_CONTACTS.vk}
              target="_blank"
              rel="noreferrer"
              aria-label="Bauman League во ВКонтакте"
              title="ВКонтакте"
            >
              <VkIcon width={18} height={18} />
            </a>
          </div>

          <Link to="/login" className="button button--primary header-login">
            Войти
          </Link>

          <button
            type="button"
            className="icon-button menu-toggle"
            aria-expanded={menuOpen}
            aria-controls="mobile-navigation"
            aria-label={menuOpen ? 'Закрыть меню' : 'Открыть меню'}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <CloseIcon width={20} height={20} /> : <MenuIcon width={20} height={20} />}
          </button>
        </div>
      </div>

      <div
        id="mobile-navigation"
        className={`mobile-nav${menuOpen ? ' is-open' : ''}`}
        aria-hidden={!menuOpen}
      >
        <div className="mobile-nav__inner">
          <nav className="mobile-nav__links" aria-label="Мобильная навигация">
            {MAIN_NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `mobile-nav__link${isActive ? ' is-active' : ''}`}
                onClick={closeMenu}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="mobile-nav__footer">
            <div className="mobile-nav__socials">
              <a
                className="mobile-nav__social-link"
                href={LEAGUE_CONTACTS.telegram}
                target="_blank"
                rel="noreferrer"
                onClick={closeMenu}
              >
                <TelegramIcon width={16} height={16} />
                <span>Telegram</span>
              </a>
              <a
                className="mobile-nav__social-link"
                href={LEAGUE_CONTACTS.vk}
                target="_blank"
                rel="noreferrer"
                onClick={closeMenu}
              >
                <VkIcon width={17} height={17} />
                <span>ВКонтакте</span>
              </a>
            </div>

            <Link
              to="/login"
              className="button button--primary mobile-nav__login"
              onClick={closeMenu}
            >
              Войти
            </Link>
          </div>
        </div>
      </div>
    </header>
  );
}
