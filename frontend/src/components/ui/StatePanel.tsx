import type { ReactNode } from 'react';
import './StatePanel.css';

type StatePanelTone = 'default' | 'error';
type StatePanelHeading = 'h1' | 'h2' | 'h3' | 'p';

interface StatePanelProps {
  icon?: ReactNode;
  eyebrow?: string;
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  tone?: StatePanelTone;
  compact?: boolean;
  titleAs?: StatePanelHeading;
}

export function StatePanel({
  icon,
  eyebrow,
  title,
  children,
  actions,
  tone = 'default',
  compact = false,
  titleAs = 'h2',
}: StatePanelProps) {
  const Heading = titleAs;

  return (
    <div
      className={`state-panel${tone === 'error' ? ' state-panel--error' : ''}${
        compact ? ' state-panel--compact' : ''
      }`}
    >
      {icon ? <div className="state-panel__icon">{icon}</div> : null}
      {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
      <Heading className="state-panel__title">{title}</Heading>
      {children ? <div className="state-panel__text">{children}</div> : null}
      {actions ? <div className="state-panel__actions">{actions}</div> : null}
    </div>
  );
}
