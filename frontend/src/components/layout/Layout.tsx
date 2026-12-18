import { Outlet, useLocation } from 'react-router-dom';
import { Footer } from './Footer';
import { Header } from './Header';
import './Layout.css';

export function Layout() {
  const location = useLocation();

  return (
    <div className="site">
      <a className="skip-link" href="#main-content">
        Перейти к содержимому
      </a>
      <Header key={`${location.pathname}${location.search}`} />
      <main id="main-content" className="site__main" tabIndex={-1}>
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
