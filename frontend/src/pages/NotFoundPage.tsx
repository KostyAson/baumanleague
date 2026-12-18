import { Link } from 'react-router-dom';
import { BallIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';

export function NotFoundPage() {
  return (
    <div className="container page">
      <header className="page-heading">
        <p className="eyebrow">
          <span className="eyebrow__dot" aria-hidden="true" />
          Ошибка 404
        </p>
        <h1>Страница не найдена</h1>
        <p className="page-heading__lead">
          Возможно, ссылка устарела или в адресе опечатка. Вернитесь на главную — там турнирные
          таблицы, матчи и команды лиги.
        </p>
      </header>

      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        title="Такой страницы нет"
        titleAs="h2"
        actions={
          <Link to="/" className="button button--dark">
            На главную
          </Link>
        }
      />
    </div>
  );
}
