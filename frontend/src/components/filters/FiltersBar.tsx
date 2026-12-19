import type { ReactNode } from 'react';
import './FiltersBar.css';

interface FiltersBarProps {
  children: ReactNode;
  summary?: ReactNode;
  actions?: ReactNode;
}

/** Панель фильтров: поля выбора слева, счётчик и действие сброса справа. */
export function FiltersBar({ children, summary, actions }: FiltersBarProps) {
  const hasMeta = Boolean(summary) || Boolean(actions);

  return (
    <div className="filters-bar">
      <div className="filters-bar__fields">{children}</div>
      {hasMeta ? (
        <div className="filters-bar__meta">
          {summary ? <span className="filters-bar__summary">{summary}</span> : null}
          {actions}
        </div>
      ) : null}
    </div>
  );
}
