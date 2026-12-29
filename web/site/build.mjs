/**
 * Builds the public site into web/dist-site: `OPENSTEUER_OPERATOR=<file.json> pnpm build:site`.
 * The file names who runs the site: { name, owner, street, city, country, email, url }.
 */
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

const shared = { root, configFile: false, define: { __OPERATOR__: JSON.stringify(operator) }, plugins: [react(), tailwindcss()], logLevel: 'warn' };
const client = await build({ ...shared, publicDir: false, build: { target: 'es2023', outDir: out, emptyOutDir: true, rollupOptions: { input: join(root, 'src/site/main.tsx') } } });
await build({ ...shared, publicDir: false, build: { ssr: join(root, 'src/site/pages.tsx'), outDir: rendered, emptyOutDir: true, rollupOptions: { output: { entryFileNames: 'pages.mjs' } } } });

const files = client.output;
const script = files.find((file) => file.type === 'chunk' && file.isEntry).fileName;
const styles = files.filter((file) => file.fileName.endsWith('.css')).map((file) => file.fileName);
const { pages, url } = await import(pathToFileURL(join(rendered, 'pages.mjs')).href);
const escape = (text) => text.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;');
const list = pages();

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
    <meta property="og:type" content="website" />
    <meta property="og:locale" content="de_DE" />
    <meta property="og:title" content="${escape(page.title)}" />
    <meta property="og:description" content="${escape(page.description)}" />
    <meta property="og:url" content="${url}${page.path}" />
    <meta property="og:image" content="${url}/preview.png" />
    <link rel="icon" href="/icon.svg" type="image/svg+xml" />
${styles.map((name) => `    <link rel="stylesheet" href="/${name}" />`).join('\n')}
  </head>
  <body>
    <div id="root">${page.html}</div>
${page.script ? `    <script type="module" src="/${script}"></script>\n` : ''}  </body>
</html>
`,
  );
}
await writeFile(join(out, 'robots.txt'), `User-agent: *\nAllow: /\nSitemap: ${url}/sitemap.xml\n`);
await writeFile(
  join(out, 'sitemap.xml'),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${list
    .filter((page) => page.index)
    .map((page) => `  <url><loc>${url}${page.path}</loc></url>`)
    .join('\n')}\n</urlset>\n`,
);
await cp(join(root, 'public'), out, { recursive: true });
await cp(join(root, 'site/static'), out, { recursive: true });
await rm(rendered, { recursive: true });
