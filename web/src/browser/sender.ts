// Runs in the hidden frame sender.html, the only place of the browser edition that may talk to another server. A frame sends
// one request to the language model or speech service somebody chose, hands the answer on piece by piece and is gone. The worker with Python
// (link.ts) builds the request and reads the answer; it and the page themselves stay bound to their own origin.

import type { ModelRequest, ToSender } from './protocol';

const over = new AbortController();
let pieces: ReadableStreamDefaultReader<Uint8Array> | undefined;

/** From here on the browser lets this frame connect to that one origin only. */
function bindTo(origin: string) {
  const policy = document.createElement('meta');
  policy.httpEquiv = 'Content-Security-Policy';
  policy.content = `connect-src ${origin}`;
  document.head.append(policy);
}

async function open({ method, url, headers, content }: ModelRequest): Promise<number> {
  // The policy language has no word for an IPv6 address.
  const { origin, hostname } = new URL(url);
  if (!hostname.startsWith('[')) bindTo(origin);
  const answer = await fetch(url, {
    method, headers, body: method === 'GET' ? undefined : content, signal: over.signal,
    // Cookies only to the own origin, where the login guards what the host includes (host.ts). Nobody else gets one, and
    // nobody a trace in the cache or the address of the page, and it never goes on to another server.
    credentials: origin === location.origin ? 'same-origin' : 'omit', cache: 'no-store', referrerPolicy: 'no-referrer', redirect: 'manual',
  });
  pieces = answer.body?.getReader();
  return answer.status;
}

async function next(): Promise<Uint8Array | null> {
  const { done, value } = (await pieces?.read()) ?? { done: true, value: undefined };
  return done ? null : value!;
}

window.addEventListener('message', ({ source, origin, ports: [port] }) => {
  if (source !== window.parent || origin !== location.origin || !port) return;
  let patience = 0;
  port.onmessage = async ({ data }: MessageEvent<ToSender>) => {
    if (data === 'stop') {
      over.abort();
      window.frameElement?.remove();
      return;
    }
    if (data !== 'next') patience = data.timeout * 1000;
    let late = false;
    const timer = setTimeout(() => {
      late = true;
      over.abort();
    }, patience);
    try {
      port.postMessage(data === 'next' ? await next() : await open(data));
    } catch {
      // The reason stays here: the browser says it only in the console, and never to a page.
      port.postMessage(late ? 'timeout' : navigator.onLine ? 'unreachable' : 'offline');
    } finally {
      clearTimeout(timer);
    }
  };
});
