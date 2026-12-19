export interface NavItem {
  to: string;
  label: string;
}

export const MAIN_NAV: NavItem[] = [
  { to: '/tournaments', label: 'Турниры' },
  { to: '/matches', label: 'Матчи' },
  { to: '/statistics', label: 'Статистика' },
  { to: '/participants', label: 'Участники' },
];
