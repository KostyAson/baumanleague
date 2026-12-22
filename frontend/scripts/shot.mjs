/**
 * Быстрый снимок одной страницы во время работы над вёрсткой.
 * Запуск: node scripts/shot.mjs /tournaments league 1440
 */
import path from 'node:path';
import { chromium } from 'playwright';

const routePath = process.argv[2] ?? '/';
const name = process.argv[3] ?? 'page';
const width = Number(process.argv[4] ?? 1440);
const height = width < 600 ? 844 : 900;
const base = process.env.BASE_URL ?? 'http://127.0.0.1:5173';
const out = path.join('/tmp/bauman-snapshots/work', `${name}-${width}.png`);

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width, height },
  deviceScaleFactor: 1,
  locale: 'ru-RU',
});
const page = await context.newPage();
await page.goto(`${base}${routePath}`, { waitUntil: 'load', timeout: 30_000 });
await page
  .waitForFunction(() => !document.querySelector('.skeleton, [aria-busy="true"]'), null, {
    timeout: 15_000,
  })
  .catch(() => {});
await page.waitForLoadState('networkidle', { timeout: 8_000 }).catch(() => {});
await page.waitForTimeout(400);
await page.screenshot({ path: out, fullPage: process.env.FULL !== '0' });
await browser.close();
console.log(out);
