import { Link } from 'react-router-dom';
import { BallIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';

interface PlaceholderPageProps {
  eyebrow: string;
  title: string;
  description: string;
}

export function PlaceholderPage({ eyebrow, title, description }: PlaceholderPageProps) {
  return (
    <div className="container page">
      <header className="page-heading">
        <p className="eyebrow">
          <span className="eyebrow__dot" aria-hidden="true" />
          {eyebrow}
        </p>
        <h1>{title}</h1>
        <p className="page-heading__lead">{description}</p>
      </header>

      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        title="Раздел скоро появится"
        titleAs="h2"
        actions={
          <Link to="/" className="button button--dark">
            На главную
          </Link>
        }
      >
        <p>
          Главная страница уже работает на данных API лиги. Остальные разделы откроются по мере
          готовности.
        </p>
      </StatePanel>
    </div>
  );
}
