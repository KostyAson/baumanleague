import { useState } from 'react';
import { getTeamInitials } from '../../lib/format';
import './TeamLogo.css';

type LogoSize = 'xs' | 'sm' | 'md' | 'lg';

interface TeamLogoProps {
  name: string;
  logoUrl?: string | null;
  size?: LogoSize;
  className?: string;
}

/**
 * Логотип команды рядом с названием. Если файл недоступен или не загружен — монограмма.
 * Компонент декоративный: название команды всегда стоит рядом текстом.
 */
export function TeamLogo({ name, logoUrl, size = 'sm', className = '' }: TeamLogoProps) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const showImage = Boolean(logoUrl) && failedUrl !== logoUrl;

  return (
    <span
      className={`team-logo team-logo--${size} ${
        showImage ? 'team-logo--image' : 'team-logo--fallback'
      }${className ? ` ${className}` : ''}`}
      aria-hidden="true"
    >
      {showImage && logoUrl ? (
        <img
          src={logoUrl}
          alt=""
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onError={() => setFailedUrl(logoUrl)}
        />
      ) : (
        <span className="team-logo__initials">{getTeamInitials(name)}</span>
      )}
    </span>
  );
}
