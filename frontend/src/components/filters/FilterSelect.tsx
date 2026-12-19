import { ChevronDownIcon } from '../ui/Icons';
import './FilterSelect.css';

export interface FilterOption {
  value: string;
  label: string;
}

interface FilterSelectProps {
  label: string;
  value: string;
  options: FilterOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  ariaLabel?: string;
}

/** Выпадающий фильтр в стиле выбора сезона. */
export function FilterSelect({
  label,
  value,
  options,
  onChange,
  disabled = false,
  ariaLabel,
}: FilterSelectProps) {
  return (
    <label className="filter-select">
      <span className="filter-select__label">{label}</span>
      <span className="filter-select__control">
        <select
          className="filter-select__input"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          disabled={disabled || options.length === 0}
          aria-label={ariaLabel ?? label}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDownIcon width={16} height={16} className="filter-select__icon" />
      </span>
    </label>
  );
}
