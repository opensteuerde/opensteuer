/**
 * Builds the public site into web/dist-site: `OPENSTEUER_OPERATOR=<file.json> pnpm build:site`.
 * The file names who runs the site: { name, owner, street, city, country, email, url }. With "launched": true and "app"
 * (where the program runs) the site is open, without them it says that it is coming. "source" and "store" are optional.
 */
import { execFileSync } from 'node:child_process';
import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { build } from 'vite';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const out = join(root, 'dist-site');
const rendered = join(root, 'node_modules/.site');
const source = process.env.OPENSTEUER_OPERATOR;
if (!source) throw new Error('OPENSTEUER_OPERATOR must name the JSON file of the operator, see web/site/build.mjs');
const operator = JSON.parse(await readFile(source, 'utf8'));
for (const key of ['name', 'owner', 'street', 'city', 'country', 'email', 'url']) {
  if (typeof operator[key] !== 'string' || !operator[key].trim()) throw new Error(`The operator file has no "${key}"`);
}
if (operator.launched !== undefined && typeof operator.launched !== 'boolean') throw new Error('"launched" in the operator file is true or false');
if (operator.launched && !operator.app) throw new Error('The operator file says "launched" but has no "app"');
for (const key of ['url', 'app', 'source', 'store']) {
  if (operator[key] && !/^https:\/\/[^\s/]+(\/[^\s]*[^\s/])?$/.test(operator[key])) throw new Error(`"${key}" in the operator file is an https address without a slash at the end`);
}
// The pages show figures of the rule files and results of the engine; an old copy of them must not go online.
execFileSync('uv', ['run', '--locked', 'python', 'scripts/site-figures.py', '--check'], { cwd: join(root, '..'), stdio: 'inherit' });

const shared = { root, configFile: false, define: { __OPERATOR__: JSON.stringify(operator) }, plugins: [react(), tailwindcss()], logLevel: 'warn' };
const client = await build({
  ...shared,
  publicDir: false,
  build: { target: 'es2023', outDir: out, emptyOutDir: true, cssCodeSplit: false, rollupOptions: { input: { main: join(root, 'src/site/main.tsx'), page: join(root, 'src/site/page.ts') } } },
});
await build({ ...shared, publicDir: false, build: { ssr: join(root, 'src/site/pages.tsx'), outDir: rendered, emptyOutDir: true, rollupOptions: { output: { entryFileNames: 'pages.mjs' } } } });

const files = client.output;
const scripts = Object.fromEntries(files.filter((file) => file.type === 'chunk' && file.isEntry).map((file) => [file.name, file.fileName]));
const styles = files.filter((file) => file.fileName.endsWith('.css')).map((file) => file.fileName);
const font = files.find((file) => /-latin-wght-normal-.*\.woff2$/.test(file.fileName)).fileName;
const { pages, texts, url } = await import(pathToFileURL(join(rendered, 'pages.mjs')).href);
const escape = (text) => text.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;');
const list = pages();
const tokens = await readFile(join(root, 'src/tokens.css'), 'utf8');
const [, dark] = /--deep: (#\w+);/.exec(tokens);

for (const page of list) {
  const file = join(out, page.file);
  await mkdir(dirname(file), { recursive: true });
  await writeFile(
    file,
    `<!doctype html>
<html lang="de">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
    <title>${escape(page.title)}</title>
    <meta name="description" content="${escape(page.description)}" />
    ${page.index ? `<link rel="canonical" href="${url}${page.path}" />` : '<meta name="robots" content="noindex" />'}
    <meta name="theme-color" content="${dark}" />
    <meta property="og:type" content="${/^\/ratgeber\/./.test(page.path) ? 'article' : 'website'}" />
    <meta property="og:site_name" content="opensteuer" />
    <meta property="og:locale" content="de_DE" />
    <meta property="og:title" content="${escape(page.title)}" />
    <meta property="og:description" content="${escape(page.description)}" />
    <meta property="og:url" content="${url}${page.path}" />
    <meta property="og:image" content="${url}${page.picture ? `/bilder/${page.picture}.png` : '/preview.png'}" />
    <meta property="og:image:width" content="1200" />
    <meta property="og:image:height" content="630" />
    <meta name="twitter:card" content="summary_large_image" />
    <link rel="icon" href="/favicon.ico" sizes="32x32" />
    <link rel="icon" href="/icon.svg" type="image/svg+xml" />
    <link rel="apple-touch-icon" href="/apple-touch-icon.png" />
    <link rel="manifest" href="/site.webmanifest" />
    <link rel="preload" href="/${font}" as="font" type="font/woff2" crossorigin />
${styles.map((name) => `    <link rel="stylesheet" href="/${name}" />`).join('\n')}
${page.data ? `    <script type="application/ld+json">${page.data}</script>\n` : ''}  </head>
  <body>
${page.before ? `    ${page.before}\n` : ''}    <div id="root">${page.html}</div>
${page.after ? `    ${page.after}\n` : ''}${page.script ? `    <script type="module" src="/${scripts[page.script]}"></script>\n` : ''}  </body>
</html>
`,
  );
}
for (const [name, text] of Object.entries(texts())) await writeFile(join(out, name), text);
// Everybody may read everything. The assistants are named because some of their operators look for their own name.
const READERS = ['Googlebot', 'Bingbot', 'Applebot', 'DuckDuckBot', 'OAI-SearchBot', 'ChatGPT-User', 'GPTBot', 'ClaudeBot', 'Claude-User', 'Claude-SearchBot', 'PerplexityBot', 'Perplexity-User', 'Google-Extended', 'Applebot-Extended', 'MistralAI-User'];
await writeFile(join(out, 'robots.txt'), `User-agent: *\n${operator.launched ? READERS.map((name) => `User-agent: ${name}\n`).join('') : ''}Allow: /\n\nSitemap: ${url}/sitemap.xml\n`);
await writeFile(
  join(out, 'sitemap.xml'),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${list
    .filter((page) => page.index)
    .map((page) => `  <url><loc>${url}${page.path}</loc>${page.changed ? `<lastmod>${page.changed}</lastmod>` : ''}</url>`)
    .join('\n')}\n</urlset>\n`,
);
await writeFile(
  join(out, 'site.webmanifest'),
  `${JSON.stringify({ name: 'opensteuer', short_name: 'opensteuer', lang: 'de', start_url: '/', display: 'browser', background_color: dark, theme_color: dark, icons: [192, 512].map((size) => ({ src: `/icon-${size}.png`, sizes: `${size}x${size}`, type: 'image/png' })) })}\n`,
);
await cp(join(root, 'public'), out, { recursive: true });
await cp(join(root, 'site/static'), out, { recursive: true });
await rm(rendered, { recursive: true });
