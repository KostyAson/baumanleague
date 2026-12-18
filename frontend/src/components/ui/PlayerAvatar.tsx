import { useState } from 'react';
import { getPlayerInitials } from '../../lib/format';
import './PlayerAvatar.css';

type AvatarSize = 'xs' | 'sm' | 'md' | 'lg';

interface PlayerAvatarProps {
  lastName: string;
  firstName: string;
  photoUrl?: string | null;
  size?: AvatarSize;
  className?: string;
}

/**
 * Фото игрока рядом с ФИО. Если фото не загружено или недоступно — инициалы.
 * Компонент декоративный: ФИО всегда стоит рядом текстом и ссылкой.
 */
export function PlayerAvatar({
  lastName,
  firstName,
  photoUrl,
  size = 'sm',
  className = '',
}: PlayerAvatarProps) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const showImage = Boolean(photoUrl) && failedUrl !== photoUrl;

  return (
    <span
      className={`player-avatar player-avatar--${size} ${
        showImage ? 'player-avatar--image' : 'player-avatar--fallback'
      }${className ? ` ${className}` : ''}`}
      aria-hidden="true"
    >
      {showImage && photoUrl ? (
        <img
          src={photoUrl}
          alt=""
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onError={() => setFailedUrl(photoUrl)}
        />
      ) : (
        <span className="player-avatar__initials">{getPlayerInitials(lastName, firstName)}</span>
      )}
    </span>
  );
}
