import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import type { HtmlTagDescriptor, Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

// Dev proxy target: the backend started with `opensteuer-app serve` (default port 8000).
const api = process.env.OPENSTEUER_API_URL || 'http://127.0.0.1:8000';

/** The page may load from and talk to its own origin only; its workers inherit that (src/browser/client.ts). */
const POLICY = [
  "default-src 'none'",
  "script-src 'self' blob: 'wasm-unsafe-eval'",
  "worker-src 'self' blob:",
  "frame-src 'self'",
  "connect-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data:",
  "img-src 'self' data:",
  // Sentences a speech service has read aloud (src/voice/server.ts); the bytes come through the frame below.
  'media-src blob:',
  "manifest-src 'self'",
  "base-uri 'none'",
  "form-action 'none'",
].join('; ');

/** The frame that asks the language model or speech service somebody chose. It binds itself to that one address before it sends (sender.ts). */
const SENDER_POLICY = ["default-src 'none'", "script-src 'self'", 'connect-src https: http:', "base-uri 'none'", "form-action 'none'"].join('; ');

const policy = (content: string): HtmlTagDescriptor => ({ tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content }, injectTo: 'head-prepend' });

/** The edition of static files (docs/app/e5e-browser-edition.md): another entry, a content policy, a service worker. */
function browserEdition(runtime: { folder: string }): Plugin {
  return {
    name: 'opensteuer-browser-edition',
    enforce: 'post',
    transformIndexHtml: {
      order: 'pre',
      handler: (html, { path }) => path === '/sender.html' ? [policy(SENDER_POLICY)] : ({
        html: html.replace('/src/main.tsx', '/src/browser/main.tsx'),
        tags: [
          policy(POLICY),
          { tag: 'link', attrs: { rel: 'manifest', href: '/manifest.webmanifest' }, injectTo: 'head' },
          { tag: 'link', attrs: { rel: 'icon', href: '/icon.svg', type: 'image/svg+xml' }, injectTo: 'head' },
        ],
      }),
    },
    generateBundle(_, bundle) {
      const built = Object.keys(bundle).filter((name) => !name.endsWith('.html'));
      const files = ['./', 'sender.html', ...built, 'manifest.webmanifest', 'icon.svg', `${runtime.folder}/pyodide.mjs`, `${runtime.folder}/pyodide.asm.mjs`];
      const pages = Object.values(bundle).map((file) => (file.fileName.endsWith('.html') && 'source' in file ? String(file.source) : ''));
      const version = createHash('sha256').update(JSON.stringify([files, pages])).digest('hex').slice(0, 12);
      const source = readFileSync('browser/sw.js', 'utf8').replace('__VERSION__', version).replace('__FILES__', JSON.stringify(files));
      this.emitFile({ type: 'asset', fileName: 'sw.js', source });
      // What the host adds to the program; it answers this address itself if there is something.
      this.emitFile({ type: 'asset', fileName: 'host.json', source: '{}' });
    },
  };
}

/** What the page says about itself (src/about). Whoever offers a changed version names their own source: OPENSTEUER_SOURCE_URL. */
function project() {
  const { version, repository } = JSON.parse(readFileSync('../package.json', 'utf8')) as { version: string; repository: string };
  const source = process.env.OPENSTEUER_SOURCE_URL ?? repository;
  if (source && !source.startsWith('https://')) throw new Error('The address of the source must begin with https://');
  return { version, source };
}

function runtimeOfBuild() {
  const list = '.browser/runtime.json';
  if (!existsSync(list)) throw new Error('Run `uv run python scripts/browser-runtime.py` first (or `pnpm build:browser`).');
  return JSON.parse(readFileSync(list, 'utf8')) as { folder: string };
}

export default defineConfig(({ mode }) => {
  const runtime = mode === 'browser' ? runtimeOfBuild() : undefined;
  return {
    plugins: [react(), tailwindcss(), runtime && browserEdition(runtime)],
    define: { __PROJECT__: JSON.stringify(project()), ...(runtime && { __RUNTIME__: JSON.stringify(runtime), __BUILD__: JSON.stringify(runtime.folder) }) },
    publicDir: runtime ? '.browser/public' : 'public',
    worker: { format: 'es' },
    server: { port: 5173, proxy: { '/api': { target: api, rewrite: (path) => path.replace(/^\/api/, '') } } },
    build: { target: 'es2023', sourcemap: false, license: { fileName: 'licences.txt' }, ...(runtime && { outDir: 'dist-browser', rollupOptions: { input: ['index.html', 'sender.html'] } }) },
    oxc: { jsx: { runtime: 'automatic' } },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test-setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      css: false,
      // How long a test takes depends on the load of the machine and says nothing about the code.
      testTimeout: 300_000,
      hookTimeout: 300_000,
      // More at once and a new worker does not answer in time on a busy machine.
      maxWorkers: 4,
    },
  };
});
