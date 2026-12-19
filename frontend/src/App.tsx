import { Route, Routes } from 'react-router-dom';
import { Layout } from './components/layout/Layout';
import { HomePage } from './pages/HomePage';
import { NotFoundPage } from './pages/NotFoundPage';
import { ParticipantsPage } from './pages/ParticipantsPage';
import { PlaceholderPage } from './pages/PlaceholderPage';
import { PlayerPage } from './pages/PlayerPage';
import { StatisticsPage } from './pages/StatisticsPage';
import { TeamPage } from './pages/TeamPage';
import { TournamentPage } from './pages/TournamentPage';
import { TournamentsPage } from './pages/TournamentsPage';

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="tournaments" element={<TournamentsPage />} />
        <Route path="tournaments/:id" element={<TournamentPage />} />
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
        <Route path="teams/:id" element={<TeamPage />} />
        <Route path="players/:id" element={<PlayerPage />} />
        <Route path="participants" element={<ParticipantsPage />} />
        <Route path="statistics" element={<StatisticsPage />} />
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
