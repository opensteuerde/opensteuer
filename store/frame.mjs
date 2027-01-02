// Puts the pictures of store/shots.sh on their ground, with a headline: node store/frame.mjs FOLDER
// Reads FOLDER/raw/<device>/*.png and writes FOLDER/store/<device>/*.png. Colours and type are those of the app (web/src/tokens.css).

import { mkdir, readdir, readFile, rm } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = fileURLToPath(new URL('../web/', import.meta.url));
const require = createRequire(join(web, 'package.json'));
const { chromium } = require('@playwright/test');

/** Size of the picture, width of the screen in it, size of the headline, height of the part above the screen; `corner` in pixels. */
const DEVICES = {
  iphone: { width: 1320, height: 2868, shot: 1040, type: 108, head: 500, corner: 118, line: 14 },
  ipad: { width: 2064, height: 2752, shot: 1700, type: 124, head: 430, corner: 52, line: 18 },
  mac: { width: 2880, height: 1800, shot: 2240, type: 104, head: 300, corner: 36, line: 0 },
};

const folder = resolve(process.argv[2] ?? 'native/build/shots');
const headlines = JSON.parse(await readFile(new URL('headlines.json', import.meta.url), 'utf8'));
const tokens = await readFile(join(web, 'src/tokens.css'), 'utf8');
const colour = (name) => new RegExp(`--${name}: (#[0-9a-f]{6})`).exec(tokens)[1];
const font = (await readFile(require.resolve('@fontsource-variable/schibsted-grotesk/files/schibsted-grotesk-latin-wght-normal.woff2'))).toString('base64');

const page = ({ width, height, shot, type, head, corner, line }, { tab, text }, picture) => {
  const light = tab === 'marker' || tab === 'page';
  return `<!doctype html><meta charset="utf-8"><style>
    @font-face { font-family: G; src: url(data:font/woff2;base64,${font}); font-weight: 400 900; }
    * { margin: 0; box-sizing: border-box; }
    body { width: ${width}px; height: ${height}px; overflow: hidden; background: ${colour(tab)}; color: ${light ? colour('on-marker') : '#fff'}; }
    h1 { display: grid; place-items: center; height: ${head}px; padding: ${head * 0.12}px ${width * 0.06}px 0; font: 750 ${type}px/1.08 G; letter-spacing: -0.03em; text-align: center; text-wrap: balance; }
    img { display: block; width: ${shot}px; margin: 0 auto; border-radius: ${corner}px; box-shadow: 0 0 0 ${line}px #17181c, 0 40px 120px rgb(0 0 0 / 0.28); }
  </style><h1>${text}</h1><img src="data:image/png;base64,${picture}">`;
};

const browser = await chromium.launch();
try {
  for (const [device, size] of Object.entries(DEVICES)) {
    const from = join(folder, 'raw', device);
    const names = (await readdir(from).catch(() => [])).filter((name) => name.endsWith('.png')).sort();
    if (names.length === 0) continue;
    const to = join(folder, 'store', device);
    await rm(to, { recursive: true, force: true });
    await mkdir(to, { recursive: true });
    const view = await browser.newPage({ viewport: { width: size.width, height: size.height } });
    for (const name of names) {
      const entry = headlines[name.slice(0, -4)];
      if (!entry) throw new Error(`no headline for ${name}`);
      await view.setContent(page(size, { ...entry, text: entry[device] ?? entry.text }, (await readFile(join(from, name))).toString('base64')));
      await view.evaluate(() => Promise.all([document.fonts.ready, document.querySelector('img').decode()]));
      await view.screenshot({ path: join(to, name) });
    }
    await view.close();
    console.log(`${device}: ${names.length}`);
  }
} finally {
  await browser.close();
}
