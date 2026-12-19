import { Link } from 'react-router-dom';
import './Brand.css';

interface BrandProps {
  onClick?: () => void;
}

export function Brand({ onClick }: BrandProps) {
  return (
    <Link
      to="/"
      onClick={onClick}
      className="brand"
      aria-label="Bauman League — Бауманская футбольная лига, на главную"
    >
      <span className="brand__crest">
        <img src="/logo.png" alt="" width={352} height={294} decoding="async" />
      </span>
      <span className="brand__copy">
        <span className="brand__name">BAUMAN LEAGUE</span>
        <span className="brand__caption">Футбольная лига МГТУ</span>
      </span>
    </Link>
  );
}
