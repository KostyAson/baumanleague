import { Link } from 'react-router-dom';
import { ArrowRightIcon } from './Icons';
import './SectionHeader.css';

interface SectionHeaderProps {
  id: string;
  title: string;
  linkTo?: string;
  linkLabel?: string;
}

export function SectionHeader({ id, title, linkTo, linkLabel }: SectionHeaderProps) {
  return (
    <div className="section-header">
      <h2 id={id} className="section-header__title">
        <span className="section-header__mark" aria-hidden="true" />
        {title}
      </h2>
      {linkTo && linkLabel ? (
        <Link to={linkTo} className="text-link section-header__link">
          {linkLabel}
          <ArrowRightIcon width={15} height={15} />
        </Link>
      ) : null}
    </div>
  );
}
