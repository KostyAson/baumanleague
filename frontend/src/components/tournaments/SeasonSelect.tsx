import type { SeasonListItem } from '../../api/client';
import { ChevronDownIcon } from '../ui/Icons';
import './SeasonSelect.css';

interface SeasonSelectProps {
  seasons: SeasonListItem[];
  value: number | null;
  onChange: (seasonId: number) => void;
  disabled?: boolean;
}

export function SeasonSelect({ seasons, value, onChange, disabled = false }: SeasonSelectProps) {
  return (
    <label className="season-select">
      <span className="season-select__label">Сезон</span>
      <span className="season-select__control">
        <select
          className="season-select__input"
          value={value ?? ''}
          onChange={(event) => onChange(Number(event.target.value))}
          disabled={disabled || seasons.length === 0}
          aria-label="Выбор сезона"
        >
          {seasons.map((season) => (
            <option key={season.id} value={season.id}>
              {season.name}
              {season.is_current ? ' — текущий' : ''}
            </option>
          ))}
        </select>
        <ChevronDownIcon width={16} height={16} className="season-select__icon" />
      </span>
    </label>
  );
}
