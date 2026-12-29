// Serves the built browser edition like a plain web host: files, and the page itself for every other address.
// Usage: node static-server.mjs <folder> <port>
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, resolve } from 'node:path';

const [folder, port] = [resolve(process.argv[2]), Number(process.argv[3])];
const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.mjs': 'text/javascript',
  '.css': 'text/css',
  '.svg': 'image/svg+xml',
  '.woff2': 'font/woff2',
  '.webmanifest': 'application/manifest+json',
};

createServer(async (request, response) => {
  const path = normalize(decodeURIComponent(new URL(request.url, 'http://localhost').pathname));
  let file = join(folder, path);
  let content = file.startsWith(folder) && extname(path) ? await readFile(file).catch(() => null) : null;
  if (content === null && extname(path)) return response.writeHead(404).end();
  if (content === null) {
    file = join(folder, 'index.html');
    content = await readFile(file);
  }
  response.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream', 'Content-Length': content.length });
  response.end(content);
}).listen(port, '127.0.0.1');
