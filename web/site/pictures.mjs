/**
 * Draws the pictures for shared links and the icons from the built site: `node site/pictures.mjs` after `pnpm build:site`
 * with a launched operator file. The results lie in site/static and are checked in, so a build needs no browser.
 */
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';

const root = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const site = join(root, 'dist-site');
const out = join(root, 'site/static');
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.js': 'text/javascript', '.png': 'image/png', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json' };
const ORIGIN = 'https://site.invalid';

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1200, height: 630 }, colorScheme: 'light', reducedMotion: 'reduce', javaScriptEnabled: true });
const page = await context.newPage();
// The page asks only for files of the build; there is no server.
await page.route('**/*', async (route) => {
  const { pathname } = new URL(route.request().url());
  const file = pathname.endsWith('/') ? `${pathname}index.html` : pathname;
  try {
    await route.fulfill({ body: await readFile(join(site, file)), contentType: TYPES[extname(file)] ?? 'text/plain' });
  } catch {
    await route.fulfill({ status: 404, body: '' });
  }
});

const addresses = [...(await readFile(join(site, 'sitemap.xml'), 'utf8')).matchAll(/<loc>https:\/\/[^/]+([^<]*)<\/loc>/g)].map(([, path]) => path).filter((path) => !['/impressum/', '/datenschutz/'].includes(path));
await mkdir(join(out, 'bilder'), { recursive: true });
for (const path of addresses) {
  await page.goto(ORIGIN + path);
  await page.evaluate((path) => {
    const title = document.querySelector('h1').textContent.replaceAll('\u00ad', '');
    const head = document.querySelector('.st-head');
    const things = path === '/' ? [...document.querySelectorAll('.lp-demo .lp-tab')] : path === '/ratgeber/' ? [...document.querySelectorAll('.st-shelf .st-tile')].filter((_, i) => [0, 7, 9, 11].includes(i)) : [];
    const brand = document.querySelector('.brand-name').outerHTML;
    const own = head?.querySelector('.thing, .person')?.outerHTML;
    const tiles = things.map((tile) => `<i data-tab="${tile.dataset.tab}">${tile.querySelector('.thing, .person').outerHTML}</i>`).join('');
    document.body.innerHTML = `<div class="poster" ${head?.dataset.tab ? `data-tab="${head.dataset.tab}"` : ''}><h1>${title}</h1><div class="${own ? 'own' : 'tiles'}">${own ?? tiles}</div><p>${brand}</p></div>`;
    const style = document.createElement('style');
    style.textContent = `
      .poster { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) 430px; gap: 50px; align-items: center; width: 1200px; height: 630px; padding: 0 70px 108px; overflow: hidden; background: var(--deep); color: var(--on-deep); }
      .poster[data-tab] { background: var(--tab); }
      .poster h1 { font-size: ${title.length > 55 ? 62 : 76}px; font-weight: 800; line-height: 1.02; letter-spacing: -0.04em; text-wrap: balance; overflow-wrap: normal; hyphens: manual; }
      .poster .thing { display: block; background: none; padding: 0; margin: 0; }
      .poster .own svg { width: 430px; height: auto; filter: drop-shadow(12px 12px 0 rgb(0 0 0 / 16%)); }
      .poster .own:has(.person) { position: absolute; right: 70px; bottom: 80px; }
      .poster .own .person svg { width: 430px; filter: none; }
      .poster .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
      .poster .tiles i { display: grid; place-items: center; padding: 22px 14px; border-radius: 22px; background: var(--tab-soft); }
      .poster .tiles svg { width: 160px; height: auto; }
      .poster p { position: absolute; right: 0; bottom: 0; left: 0; padding: 20px 70px 22px; background: var(--page); color: var(--ink); font-size: 50px; line-height: 1; }
      .poster .brand-name { font-size: inherit; }`;
    document.head.append(style);
    const text = document.querySelector('h1');
    for (let size = 76; text.scrollWidth > text.clientWidth && size > 40; size -= 2) text.style.fontSize = `${size}px`;
  }, path);
  await page.evaluate(() => document.fonts.ready);
  const name = path === '/' ? 'start' : path.split('/').filter(Boolean).at(-1);
  await page.screenshot({ path: join(out, 'bilder', `${name}.png`) });
}

const svg = await readFile(join(root, 'public/icon.svg'), 'utf8');
const draw = async (size, padding = 0, ground = 'transparent') => {
  await page.setViewportSize({ width: size, height: size });
  await page.setContent(`<style>html, body { margin: 0; background: ${ground}; } svg { display: block; width: ${size - 2 * padding}px; height: ${size - 2 * padding}px; margin: ${padding}px; }</style>${svg}`);
  return page.screenshot({ omitBackground: true });
};
for (const size of [192, 512]) await writeFile(join(out, `icon-${size}.png`), await draw(size));
const marker = /--marker: (#\w+);/.exec(await readFile(join(root, 'src/tokens.css'), 'utf8'))[1];
await writeFile(join(out, 'apple-touch-icon.png'), await draw(180, 0, marker));
// An .ico file with one PNG of 32 pixels: header, one entry, the picture.
const small = await draw(32);
const header = Buffer.alloc(22);
header.writeUInt16LE(1, 2);
header.writeUInt16LE(1, 4);
header.writeUInt8(32, 6);
header.writeUInt8(32, 7);
header.writeUInt16LE(1, 10);
header.writeUInt16LE(32, 12);
header.writeUInt32LE(small.length, 14);
header.writeUInt32LE(22, 18);
await writeFile(join(out, 'favicon.ico'), Buffer.concat([header, small]));
await browser.close();
