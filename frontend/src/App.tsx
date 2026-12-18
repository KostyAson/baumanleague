import { Route, Routes } from 'react-router-dom';
import { Layout } from './components/layout/Layout';
import { HomePage } from './pages/HomePage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PlaceholderPage } from './pages/PlaceholderPage';

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route
          path="tournaments"
          element={
            <PlaceholderPage
              eyebrow="Соревнования"
              title="Турниры"
              description="Лиги дивизионов, Кубок специалистов и Суперкубок: таблицы, сетки и лучшие игроки турниров."
            />
          }
        />
        <Route
          path="tournaments/:id"
          element={
            <PlaceholderPage
              eyebrow="Турнир"
              title="Страница турнира"
              description="Таблица, сетка плей-офф и лидеры турнира."
            />
          }
        />
        <Route
          path="matches"
          element={
            <PlaceholderPage
              eyebrow="Календарь"
              title="Матчи"
              description="Расписание ближайших игр и результаты всех сыгранных матчей сезона."
            />
          }
        />
        <Route
          path="matches/:id"
          element={
            <PlaceholderPage
              eyebrow="Матч"
              title="Протокол матча"
              description="Составы, события, счёт и статистика игроков матча."
            />
          }
        />
        <Route
          path="teams/:id"
          element={
            <PlaceholderPage
              eyebrow="Профиль"
              title="Команда"
              description="Заявка, результаты и история выступлений команды."
            />
          }
        />
        <Route
          path="participants"
          element={
            <PlaceholderPage
              eyebrow="Участники"
              title="Команды и игроки"
              description="Список команд и игроков — участников Бауманской футбольной лиги."
            />
          }
        />
        <Route
          path="statistics"
          element={
            <PlaceholderPage
              eyebrow="Статистика"
              title="Статистика игроков"
              description="Бомбардиры, ассистенты и лидеры по «гол + пас» в турнирах сезона."
            />
          }
        />
        <Route
          path="login"
          element={
            <PlaceholderPage
              eyebrow="Личный кабинет"
              title="Вход"
              description="Кабинеты капитана команды, судьи и администратора лиги."
            />
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
