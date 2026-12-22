/**
 * Снимки публичных страниц: скриншоты (десктоп и телефон) и текст страницы.
 * Нужен, чтобы сравнивать «до/после» редизайна и проверять, что информация не потерялась.
 *
 * Запуск: node scripts/snap.mjs before
 * Результат: /tmp/bauman-snapshots/<label>/
 */
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const API = process.env.API_URL ?? 'http://127.0.0.1:8000/api/v1';
const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:5173';
const label = process.argv[2] ?? 'before';
const outDir = path.join('/tmp/bauman-snapshots', label);

async function api(url) {
  try {
    const response = await fetch(`${API}${url}`);
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

async function buildRoutes() {
  const routes = [
    { name: 'home', path: '/' },
    { name: 'tournaments', path: '/tournaments' },
    { name: 'matches', path: '/matches' },
    { name: 'participants', path: '/participants' },
    { name: 'participants-players', path: '/participants?view=players' },
    { name: 'statistics', path: '/statistics' },
    { name: 'login', path: '/login' },
    { name: 'not-found', path: '/no-such-page' },
  ];

  const seasons = await api('/seasons?limit=1');
  const seasonId = seasons?.items?.[0]?.id;

  if (seasonId) {
    const season = await api(`/seasons/${seasonId}`);
    const tournaments = season?.tournaments ?? [];
    const league = tournaments.find((item) => item.type === 'league' && item.division);
    const cup = tournaments.find((item) => item.type === 'cup');
    const supercup = tournaments.find((item) => item.type === 'supercup');

    if (league) {
      routes.push({ name: 'tournament-league', path: `/tournaments/${league.id}` });
      routes.push({
        name: 'statistics-filtered',
        path: `/statistics?season=${seasonId}&tournament=${league.id}`,
      });
      const leagueMatches = await api(`/matches?tournament=${league.id}&status=finished&limit=1`);
      if (leagueMatches?.items?.[0]) {
        routes.push({
          name: 'match-finished',
          path: `/matches/${leagueMatches.items[0].id}`,
        });
      }
      const leaders = await api(`/stats/leaders?tournament=${league.id}&metric=goals&limit=1`);
      if (leaders?.items?.[0]?.player?.id) {
        routes.push({ name: 'player', path: `/players/${leaders.items[0].player.id}` });
      }
    }
    if (cup) routes.push({ name: 'tournament-cup', path: `/tournaments/${cup.id}` });
    if (supercup) routes.push({ name: 'tournament-supercup', path: `/tournaments/${supercup.id}` });

    routes.push({ name: 'tournaments-season', path: `/tournaments?season=${seasonId}` });
  }

  const teams = await api('/teams?limit=30');
  const teamWithLogo = teams?.items?.find((team) => team.logo_url);
  const teamWithoutLogo = teams?.items?.find((team) => !team.logo_url);
  if (teamWithLogo) routes.push({ name: 'team', path: `/teams/${teamWithLogo.id}` });
  if (teamWithoutLogo) routes.push({ name: 'team-no-logo', path: `/teams/${teamWithoutLogo.id}` });

  const freeAgents = await api('/players?free_agent=true&limit=1');
  if (freeAgents?.items?.[0]) {
    routes.push({ name: 'player-free-agent', path: `/players/${freeAgents.items[0].id}` });
  }

  const scheduled = await api('/matches?status=scheduled&limit=1');
  if (scheduled?.items?.[0]) {
    routes.push({ name: 'match-scheduled', path: `/matches/${scheduled.items[0].id}` });
  }

  const postponed = await api('/matches?status=postponed&limit=1');
  if (postponed?.items?.[0]) {
    routes.push({ name: 'match-postponed', path: `/matches/${postponed.items[0].id}` });
  }

  return routes;
}

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const routes = await buildRoutes();
  const browser = await chromium.launch();
  const manifest = [];

  for (const route of routes) {
    const url = `${BASE}${route.path}`;
    const shots = {};

    for (const viewport of [
      { suffix: '1440', width: 1440, height: 900 },
      { suffix: '390', width: 390, height: 844 },
    ]) {
      const context = await browser.newContext({
        viewport: { width: viewport.width, height: viewport.height },
        deviceScaleFactor: 1,
        locale: 'ru-RU',
      });
      const page = await context.newPage();
      try {
        await page.goto(url, { waitUntil: 'load', timeout: 30_000 });
        await page
          .waitForFunction(() => !document.querySelector('.skeleton, [aria-busy="true"]'), null, {
            timeout: 15_000,
          })
          .catch(() => {});
        await page.waitForLoadState('networkidle', { timeout: 8_000 }).catch(() => {});
        await page.waitForTimeout(400);

        const file = path.join(outDir, `${route.name}-${viewport.suffix}.png`);
        await page.screenshot({ path: file, fullPage: true });
        shots[viewport.suffix] = file;

        if (viewport.suffix === '1440') {
          const text = await page.evaluate(() => document.body.innerText);
          fs.writeFileSync(path.join(outDir, `${route.name}.txt`), text, 'utf8');
        }
      } catch (error) {
        console.error(`! ${route.name} @${viewport.suffix}: ${error.message}`);
      } finally {
        await context.close();
      }
    }

    manifest.push({ ...route, ...shots });
    console.log(`✓ ${route.name} (${route.path})`);
  }

  fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify(manifest, null, 2), 'utf8');
  await browser.close();
  console.log(`\nГотово: ${outDir}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
