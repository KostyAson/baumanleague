import { ChevronLeftIcon, ChevronRightIcon } from './Icons';
import './Pagination.css';

interface PaginationProps {
  summary: string;
  page: number;
  pageCount: number;
  onPageChange: (page: number) => void;
  disabled?: boolean;
}

export function Pagination({
  summary,
  page,
  pageCount,
  onPageChange,
  disabled = false,
}: PaginationProps) {
  const safePageCount = Math.max(1, pageCount);
  const safePage = Math.min(Math.max(1, page), safePageCount);

  return (
    <nav className="pagination" aria-label="Постраничная навигация">
      <span className="pagination__summary">{summary}</span>
      <div className="pagination__controls">
        <button
          type="button"
          className="pagination__button"
          onClick={() => onPageChange(safePage - 1)}
          disabled={disabled || safePage <= 1}
        >
          <ChevronLeftIcon width={14} height={14} />
          Назад
        </button>
        <span className="pagination__page" aria-live="polite">
          {safePage} / {safePageCount}
        </span>
        <button
          type="button"
          className="pagination__button"
          onClick={() => onPageChange(safePage + 1)}
          disabled={disabled || safePage >= safePageCount}
        >
          Вперёд
          <ChevronRightIcon width={14} height={14} />
        </button>
      </div>
    </nav>
  );
}
